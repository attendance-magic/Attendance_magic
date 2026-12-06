# Face matching with AWS Rekognition — setup

With AWS configured, the student's phone only does the liveness challenge and
sends **one photo**. The backend asks AWS Rekognition whose face it is and marks
attendance for that student. The phone no longer downloads the face-recognition
models, and nobody can mark attendance for someone else by typing their roll
number.

Without the AWS keys, the app keeps working the old way (face check on the phone).

## 1. Create the AWS user (one time)

1. Sign in to the AWS console (create an account at aws.amazon.com if needed).
2. **Billing → Budgets → Create budget** → a monthly cost budget (for example
   ₹500) with an email alert, so there are no surprises.
3. Open **IAM → Users → Create user**, name it `attendance-magic-backend`.
   Do **not** give it console access.
4. On the user: **Permissions → Add permissions → Create inline policy → JSON**,
   paste this, and save it as `attendance-magic-rekognition`:

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": [
           "rekognition:CreateCollection",
           "rekognition:IndexFaces",
           "rekognition:SearchFacesByImage",
           "rekognition:DeleteFaces"
         ],
         "Resource": "arn:aws:rekognition:ap-south-1:*:collection/attendance-magic-students"
       },
       {
         "Effect": "Allow",
         "Action": [
           "rekognition:DetectFaces",
           "rekognition:CompareFaces"
         ],
         "Resource": "*"
       }
     ]
   }
   ```

5. **Security credentials → Create access key → "Application running outside
   AWS"**. Copy the *Access key ID* and *Secret access key* (the secret is shown
   only once). Never put them in the code or in GitHub.

## 2. Add the keys to the backend on Vercel

Backend project on Vercel → **Settings → Environment Variables** (Production):

| Name | Value |
| --- | --- |
| `AWS_ACCESS_KEY_ID` | the access key ID |
| `AWS_SECRET_ACCESS_KEY` | the secret access key |
| `AWS_REGION` | `ap-south-1` |
| `FACE_MATCH_THRESHOLD` | `90` (optional; percent similarity needed for a match) |

Then **Deployments → ⋯ → Redeploy** so the new variables are used.

## 3. Database column (before deploying this code)

This change adds the column `rekognition_face_id` to the student table. Run the
migration against the Supabase database **before** the new backend goes live:

```bash
cd backend
python manage.py migrate
```

(with `DATABASE_URL` pointing at Supabase, as in `backend/.env`).

## 4. Add students who registered before AWS

Students registered earlier have only a photo on Cloudinary. Add them to AWS
once (with the AWS variables and `DATABASE_URL` set in your shell):

```bash
cd backend
python manage.py index_student_faces --dry-run   # see who will be added
python manage.py index_student_faces
```

Students it reports as `FAILED` (unclear photo, two faces...) must register
again.

## How it behaves

- **Registration:** the photo must contain exactly one clear face. The same
  face cannot be registered under a second roll number.
- **Live check:** the phone asks for one random move out of four: turn the
  head left/right, look up/down, smile, or blink. It takes two photos
  automatically: looking straight, and while doing the move. The server checks
  the move in the photos with `DetectFaces` (head turn at least
  `MIN_TURN_DEGREES`, default 20°; up/down at least `MIN_TILT_DEGREES`, default
  10°; smile only in the second photo; eyes closed only in the second photo) and
  that both show the same person (`CompareFaces`). A flat photo or a phone
  screen being tilted or shaken doesn't pass. It is not as strong as AWS Face
  Liveness: a video of the student doing the move can still pass.
- **Attendance:** the server re-checks the location (same radius and accuracy
  rules) and then finds the student by face. The roll number and name come from
  the registered student, not from the phone.
- If AWS is unreachable, the student sees "Face check is temporarily
  unavailable" and can try again.

## Cost

Rekognition charges per image analysed. Registration uses 2 calls per student
(check for duplicates + add). Attendance uses 4 calls per student per session
(2 × angle check, same-person check, find student).
Check the current prices for your region on the AWS Rekognition pricing page
and keep the budget alert from step 1.
