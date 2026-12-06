import base64
import itertools
import io
from datetime import timedelta
from unittest.mock import MagicMock, patch

from botocore.exceptions import ClientError
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from attendance import face_service
from attendance.models import AttendanceRecord, AttendanceSession, Student


def photo_data_url():
    image = Image.new("RGB", (64, 64), (200, 150, 120))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG")
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


def client_error(code):
    return ClientError({"Error": {"Code": code, "Message": code}}, "op")


FACULTY_LAT, FACULTY_LON = 17.385, 78.4867


class ServerFaceMatchTests(TestCase):
    def setUp(self):
        self.rekognition = MagicMock()
        patches = [
            patch.object(face_service, "is_enabled", return_value=True),
            patch.object(face_service, "_client", return_value=self.rekognition),
            patch("attendance.views.cloudinary.uploader.upload",
                  return_value={"secure_url": "https://example.com/face.jpg"}),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        self.api = APIClient()
        faculty = User.objects.create_user("faculty", password="unused-test-pw-123")
        self.session = AttendanceSession.objects.create(
            faculty=faculty,
            faculty_latitude=FACULTY_LAT,
            faculty_longitude=FACULTY_LON,
            radius=100,
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        self.vinay = Student.objects.create(
            name="Vinay", roll_number="23K91A6740", department="CSE", section="A",
            rekognition_face_id="face-vinay",
        )
        Student.objects.create(
            name="Suchan", roll_number="25K91A0514", department="CSE", section="A",
            rekognition_face_id="face-suchan",
        )

    def mark(self, **overrides):
        payload = {
            "session_id": self.session.id,
            "device_id": "device-1",
            "face_image": photo_data_url(),
            "pose_image": photo_data_url(),
            "latitude": FACULTY_LAT + 0.0001,  # about 11 m away
            "longitude": FACULTY_LON,
            "accuracy": 20,
        }
        payload.update(overrides)
        return self.api.post("/api/mark-attendance/", payload, format="json")

    def live(self, front_yaw=2.0, turn_yaw=35.0, same_person=98.0, faces=1,
             front_pitch=0.0, action_pitch=0.0, front_smile=False, action_smile=False,
             front_eyes_open=True, action_eyes_open=True):
        """Fake AWS answers for the two live-check photos."""
        def detail(yaw, pitch, smile, eyes_open):
            return {
                "Pose": {"Yaw": yaw, "Pitch": pitch, "Roll": 0.0},
                "Smile": {"Value": smile, "Confidence": 95.0},
                "EyesOpen": {"Value": eyes_open, "Confidence": 95.0},
            }
        # front photo, action photo, front photo, action photo, ... (for repeated attempts)
        self.rekognition.detect_faces.side_effect = itertools.cycle([
            {"FaceDetails": [detail(front_yaw, front_pitch, front_smile, front_eyes_open)] * faces},
            {"FaceDetails": [detail(turn_yaw, action_pitch, action_smile, action_eyes_open)] * faces},
        ])
        self.rekognition.compare_faces.return_value = {
            "FaceMatches": [{"Similarity": same_person}] if same_person else []
        }

    def matches(self, face_id, similarity=99.0):
        self.live()
        self.rekognition.search_faces_by_image.return_value = {
            "FaceMatches": [{"Similarity": similarity, "Face": {"FaceId": face_id}}]
        }

    # ---- attendance ----

    def test_session_tells_phone_to_use_server_matching(self):
        response = self.api.get(f"/api/session/{self.session.id}/")
        self.assertEqual(response.json()["face_match"], "server")

    def test_recognised_face_marks_that_student_ignoring_sent_roll_number(self):
        self.matches("face-vinay")
        response = self.mark(roll_number="25K91A0514", name="Suchan")  # attempt at proxy

        self.assertEqual(response.status_code, 200, response.json())
        record = AttendanceRecord.objects.get()
        self.assertEqual((record.roll_number, record.name), ("23K91A6740", "Vinay"))

    def test_unknown_face_is_rejected(self):
        self.live()
        self.rekognition.search_faces_by_image.return_value = {"FaceMatches": []}
        response = self.mark()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "not_registered")
        self.assertFalse(AttendanceRecord.objects.exists())

    def test_photo_without_face_is_rejected(self):
        self.rekognition.detect_faces.side_effect = client_error("InvalidParameterException")
        response = self.mark()
        self.assertEqual(response.status_code, 400)
        self.assertIn("No clear face", response.json()["message"])

    def test_outside_radius_is_rejected_before_calling_aws(self):
        response = self.mark(latitude=FACULTY_LAT + 0.01)  # about 1.1 km away
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "location")
        self.rekognition.search_faces_by_image.assert_not_called()

    def test_missing_location_is_rejected(self):
        response = self.mark(latitude=None, longitude=None)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "location")

    def test_same_student_cannot_mark_twice(self):
        self.matches("face-vinay")
        self.assertEqual(self.mark().status_code, 200)
        second = self.mark(device_id="device-2")
        self.assertEqual(second.status_code, 400)
        self.assertIn("already marked", second.json()["message"])

    def test_same_device_cannot_mark_two_students(self):
        self.matches("face-vinay")
        self.assertEqual(self.mark().status_code, 200)
        self.matches("face-suchan")
        second = self.mark()
        self.assertEqual(second.status_code, 400)
        self.assertIn("device", second.json()["message"])

    def test_shaken_photo_without_real_turn_is_rejected(self):
        self.matches("face-vinay")
        self.live(front_yaw=1.0, turn_yaw=6.0)  # a flat photo barely changes angle
        response = self.mark()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "liveness")
        self.rekognition.search_faces_by_image.assert_not_called()
        self.assertFalse(AttendanceRecord.objects.exists())

    def test_different_person_in_turn_photo_is_rejected(self):
        self.matches("face-vinay")
        self.live(same_person=40.0)
        response = self.mark()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "liveness")

    def test_two_faces_in_live_photo_is_rejected(self):
        self.matches("face-vinay")
        self.live(faces=2)
        response = self.mark()
        self.assertEqual(response.status_code, 400)
        self.assertIn("Only your face", response.json()["message"])

    def test_missing_turn_photo_is_rejected(self):
        self.matches("face-vinay")
        response = self.mark(pose_image=None)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "liveness")

    def test_turn_to_either_side_is_accepted(self):
        self.matches("face-vinay")
        self.live(front_yaw=-3.0, turn_yaw=-30.0)
        self.assertEqual(self.mark().status_code, 200)

    def test_look_up_or_down_with_real_tilt_is_accepted(self):
        self.matches("face-vinay")
        self.live(turn_yaw=2.0, front_pitch=1.0, action_pitch=-18.0)
        self.assertEqual(self.mark(challenge="LOOK_DOWN").status_code, 200)

    def test_look_up_without_real_tilt_is_rejected(self):
        self.matches("face-vinay")
        self.live(turn_yaw=2.0, front_pitch=1.0, action_pitch=4.0)
        response = self.mark(challenge="LOOK_UP")
        self.assertEqual(response.json()["code"], "liveness")
        self.assertFalse(AttendanceRecord.objects.exists())

    def test_smile_is_accepted(self):
        self.matches("face-vinay")
        self.live(turn_yaw=2.0, action_smile=True)
        self.assertEqual(self.mark(challenge="SMILE").status_code, 200)

    def test_smile_on_both_photos_is_rejected(self):
        # A smiling photo held up for both pictures
        self.matches("face-vinay")
        self.live(turn_yaw=2.0, front_smile=True, action_smile=True)
        self.assertEqual(self.mark(challenge="SMILE").json()["code"], "liveness")

    def test_no_smile_is_rejected(self):
        self.matches("face-vinay")
        self.live(turn_yaw=2.0)
        self.assertEqual(self.mark(challenge="SMILE").json()["code"], "liveness")

    def test_blink_is_accepted(self):
        self.matches("face-vinay")
        self.live(turn_yaw=2.0, action_eyes_open=False)
        self.assertEqual(self.mark(challenge="BLINK").status_code, 200)

    def test_photo_that_never_blinks_is_rejected(self):
        self.matches("face-vinay")
        self.live(turn_yaw=2.0)
        self.assertEqual(self.mark(challenge="BLINK").json()["code"], "liveness")

    def test_unknown_challenge_is_rejected(self):
        self.matches("face-vinay")
        self.assertEqual(self.mark(challenge="WAVE").json()["code"], "liveness")

    def test_aws_outage_returns_503(self):
        self.rekognition.detect_faces.side_effect = client_error("ThrottlingException")
        response = self.mark()
        self.assertEqual(response.status_code, 503)

    def test_expired_session_is_rejected(self):
        self.session.expires_at = timezone.now() - timedelta(minutes=1)
        self.session.save()
        self.assertEqual(self.mark().status_code, 400)

    # ---- registration ----

    def register(self, roll="21K91A0001"):
        return self.api.post("/api/students/register/", {
            "name": "New Student", "roll_number": roll, "department": "CSE",
            "section": "B", "face_image": photo_data_url(),
        }, format="json")

    def test_registration_indexes_face(self):
        self.rekognition.search_faces_by_image.return_value = {"FaceMatches": []}
        self.rekognition.index_faces.return_value = {
            "FaceRecords": [{"Face": {"FaceId": "face-new"}}], "UnindexedFaces": []
        }
        response = self.register()
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(Student.objects.get(roll_number="21K91A0001").rekognition_face_id, "face-new")
        self.assertEqual(self.rekognition.index_faces.call_args.kwargs["ExternalImageId"], "21K91A0001")

    def test_same_face_cannot_register_second_roll_number(self):
        self.matches("face-vinay")
        response = self.register()
        self.assertEqual(response.status_code, 400)
        self.assertIn("23K91A6740", response.json()["message"])
        self.rekognition.index_faces.assert_not_called()

    def test_photo_with_two_faces_is_rejected_and_cleaned_up(self):
        self.rekognition.search_faces_by_image.return_value = {"FaceMatches": []}
        self.rekognition.index_faces.return_value = {
            "FaceRecords": [{"Face": {"FaceId": "face-x"}}],
            "UnindexedFaces": [{"Reasons": ["EXCEEDS_MAX_FACES"]}],
        }
        response = self.register()
        self.assertEqual(response.status_code, 400)
        self.assertIn("Only your face", response.json()["message"])
        self.rekognition.delete_faces.assert_called_once()
        self.assertFalse(Student.objects.filter(roll_number="21K91A0001").exists())

    def test_duplicate_roll_number_is_rejected_without_aws(self):
        response = self.register(roll="23k91a6740")
        self.assertEqual(response.status_code, 400)
        self.rekognition.index_faces.assert_not_called()


class WithoutAwsTests(TestCase):
    """Without AWS keys the app keeps the old on-phone face check."""

    def setUp(self):
        p = patch.object(face_service, "is_enabled", return_value=False)
        p.start()
        self.addCleanup(p.stop)
        faculty = User.objects.create_user("faculty2", password="unused-test-pw-123")
        self.session = AttendanceSession.objects.create(
            faculty=faculty, faculty_latitude=FACULTY_LAT, faculty_longitude=FACULTY_LON,
            radius=100, expires_at=timezone.now() + timedelta(minutes=10),
        )

    def test_session_reports_client_mode(self):
        response = APIClient().get(f"/api/session/{self.session.id}/")
        self.assertEqual(response.json()["face_match"], "client")

    def test_old_mark_attendance_still_works(self):
        response = APIClient().post("/api/mark-attendance/", {
            "session_id": self.session.id, "name": "Vinay", "roll_number": "23K91A6740",
            "department": "CSE", "section": "A", "device_id": "d1", "face_image": "x",
        }, format="json")
        self.assertEqual(response.status_code, 200, response.json())
