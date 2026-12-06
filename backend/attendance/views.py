from rest_framework.decorators import api_view
from rest_framework.response import Response
from math import radians, sin, cos, sqrt, atan2
from django.utils import timezone
from datetime import timedelta
from django.db.models import Count
from face.models import SessionFace

def cosine_similarity(vec1, vec2):
    dot_product = sum(a * b for a, b in zip(vec1, vec2))
    magnitude1 = sqrt(sum(a * a for a in vec1))
    magnitude2 = sqrt(sum(b * b for b in vec2))
    if magnitude1 == 0 or magnitude2 == 0:
        return 0.0
    return dot_product / (magnitude1 * magnitude2)


from django.http import HttpResponse
from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import permission_classes
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from face.models import SessionFace
from django.db.models.functions import TruncDate
from .models import AttendanceSession, AttendanceRecord, Student
from .serializers import (
    AttendanceSessionSerializer,
    AttendanceRecordSerializer,
    StudentSerializer
)
import cloudinary.uploader
from . import face_service

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def faculty_profile(request):

    return Response({

        "username": request.user.username,

        "email": request.user.email,

        "id": request.user.id

    })
def calculate_distance(lat1, lon1, lat2, lon2):

    R = 6371000

    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)

    a = (
        sin(dlat / 2) ** 2
        + cos(radians(lat1))
        * cos(radians(lat2))
        * sin(dlon / 2) ** 2
    )

    c = 2 * atan2(
        sqrt(a),
        sqrt(1 - a)
    )

    return R * c


# @api_view(["POST"])
# @permission_classes([IsAuthenticated])
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def start_session(request):

    data = request.data.copy()

    active_session = AttendanceSession.objects.filter(
        faculty=request.user,
        is_active=True,
        expires_at__gt=timezone.now()
    ).first()

    if active_session:

        return Response(
            {
                "message": "A session is already active. Please end it first."
            },
            status=400
        )

    duration = int(
        data.get("duration_minutes", 2)
    )

    data["expires_at"] = (
        timezone.now() +
        timedelta(minutes=duration)
    )

    serializer = AttendanceSessionSerializer(data=data)

    if serializer.is_valid():

        session = serializer.save(
            faculty=request.user
        )

        attendance_link = (
            f"https://attendance-magic-xi.vercel.app/attendance/{session.id}"
        )

        return Response({

            "message": "Attendance Session Created",

            "session_id": session.id,

            "attendance_link": attendance_link,

            "data": AttendanceSessionSerializer(session).data

        })

    return Response(serializer.errors, status=400)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def active_session(request):

    AttendanceSession.objects.filter(
        expires_at__lt=timezone.now(),
        is_active=True
    ).update(
        is_active=False
    )

    # Only this faculty's own running session
    session = AttendanceSession.objects.filter(
        faculty=request.user,
        is_active=True
    ).first()

    if not session:
        return Response(
            {"message": "No Active Session"},
            status=404
        )

    serializer = AttendanceSessionSerializer(
        session
    )

    return Response(
        serializer.data
    )

@api_view(["GET"])
def session_details(request, session_id):

    try:

        session = AttendanceSession.objects.get(
            id=session_id,
            is_active=True
        )

    except AttendanceSession.DoesNotExist:

        return Response(
            {
                "message": "Session Not Found"
            },
            status=404
        )

    if timezone.now() > session.expires_at:

        session.is_active = False
        session.save()

        return Response(
            {
                "message": "Session Expired"
            },
            status=400
        )

    return Response({

        "id": session.id,

        "department": session.department,

        "section": session.section,

        "faculty": session.faculty.username,

        "radius": session.radius,

        "expires_at": session.expires_at,

        "is_active": session.is_active,

        # "server": phone sends one photo, server matches it with AWS Rekognition
        # "client": old on-phone face check
        "face_match": "server" if face_service.is_enabled() else "client"

    })


MAX_GPS_ACCURACY_METERS = 200


def _location_problem(session, latitude, longitude, accuracy):
    """Same rules as verify_location. Returns None if OK, else a message."""
    try:
        latitude = float(latitude)
        longitude = float(longitude)
    except (TypeError, ValueError):
        return "Location is missing. Please verify your location again."

    try:
        accuracy = float(accuracy)
    except (TypeError, ValueError):
        accuracy = 9999.0

    if accuracy > MAX_GPS_ACCURACY_METERS:
        return "Location accuracy is too low. Please verify your location again."

    distance = calculate_distance(
        session.faculty_latitude,
        session.faculty_longitude,
        latitude,
        longitude,
    )
    if distance > session.radius:
        return "You are outside the attendance area."

    return None


@api_view(["POST"])
def verify_location(request):

    session_id = request.data.get("session_id")
    student_lat = request.data.get("latitude")
    student_lon = request.data.get("longitude")
    gps_accuracy = request.data.get("accuracy", 0)

    if not session_id:
        return Response(
            {"message": "Session ID is required"},
            status=400
        )

    try:
        session = AttendanceSession.objects.get(
            id=session_id,
            is_active=True
        )

    except AttendanceSession.DoesNotExist:

        return Response(
            {"message": "Attendance Session Not Found"},
            status=404
        )

    if timezone.now() > session.expires_at:

        session.is_active = False
        session.save()

        return Response(
            {"message": "Attendance Session Expired"},
            status=400
        )

    try:
        accuracy = float(gps_accuracy)
    except (ValueError, TypeError):
        accuracy = 9999.0

    distance = calculate_distance(
        session.faculty_latitude,
        session.faculty_longitude,
        float(student_lat),
        float(student_lon)
    )

    if accuracy > 200:
        verified = False
        reason = "accuracy_too_low"
    elif distance > session.radius:
        verified = False
        reason = "outside_radius"
    else:
        verified = True
        reason = "verified"

    return Response({
        "verified": verified,
        "reason": reason,
        "distance": round(distance, 2),
        "radius": session.radius,
        "effective_radius": session.radius,
        "department": session.department,
        "section": session.section,
        "gps_accuracy": round(accuracy, 2),
        "faculty_latitude": session.faculty_latitude,
        "faculty_longitude": session.faculty_longitude,
        "student_latitude": float(student_lat),
        "student_longitude": float(student_lon),
    })
@api_view(["POST"])
def mark_attendance(request):

    if face_service.is_enabled():
        return _mark_attendance_with_server_face_match(request)

    session_id = request.data.get("session_id")
    roll_number = request.data.get("roll_number")
    device_id = request.data.get("device_id")
    face_image = request.data.get("face_image")

    # ----------------------------
    # Validate Face Image
    # ----------------------------
    if not face_image:
        return Response(
            {
                "message": "Face image is required."
            },
            status=400
        )

    # ----------------------------
    # Validate Session
    # ----------------------------
    try:
        session = AttendanceSession.objects.get(
            id=session_id,
            is_active=True
        )

    except AttendanceSession.DoesNotExist:

        return Response(
            {
                "message": "Attendance Session Not Found"
            },
            status=404
        )

    # ----------------------------
    # Check Session Expiry
    # ----------------------------
    if timezone.now() > session.expires_at:

        session.is_active = False
        session.save()

        return Response(
            {
                "message": "Attendance Session Expired"
            },
            status=400
        )



    # ----------------------------
    # Roll Number Check
    # ----------------------------
    if AttendanceRecord.objects.filter(
        session=session,
        roll_number=roll_number
    ).exists():

        return Response(
            {
                "message": "Attendance already marked with this Roll Number."
            },
            status=400
        )

    # ----------------------------
    # Device Check
    # ----------------------------
    if AttendanceRecord.objects.filter(
        session=session,
        device_id=device_id
    ).exists():

        return Response(
            {
                "message": "Attendance has already been submitted from this device."
            },
            status=400
        )

    # ----------------------------
    # Save Attendance
    # ----------------------------
    data = request.data.copy()
    data["session"] = session.id

    serializer = AttendanceRecordSerializer(
        data=data
    )

    if serializer.is_valid():

        attendance = serializer.save()

        # ----------------------------
        # Save Face Reference
        # ----------------------------
        SessionFace.objects.create(
            session=session,
            attendance=attendance,
            embedding=[]
        )

        return Response(
            {
                "message": "Attendance Marked Successfully",
                "data": serializer.data
            }
        )

    return Response(
        {
            "errors": serializer.errors
        },
        status=400
    )
def _mark_attendance_with_server_face_match(request):
    """The phone sends a photo + location; the server works out who it is."""

    session_id = request.data.get("session_id")
    device_id = request.data.get("device_id")
    face_image = request.data.get("face_image")

    session = AttendanceSession.objects.filter(id=session_id, is_active=True).first()
    if not session:
        return Response({"message": "Attendance Session Not Found"}, status=404)

    if timezone.now() > session.expires_at:
        session.is_active = False
        session.save()
        return Response({"message": "Attendance Session Expired"}, status=400)

    problem = _location_problem(
        session,
        request.data.get("latitude"),
        request.data.get("longitude"),
        request.data.get("accuracy"),
    )
    if problem:
        return Response({"message": problem, "code": "location"}, status=400)

    pose_image = request.data.get("pose_image")
    if not pose_image:
        return Response(
            {"message": "Live check photos are missing. Please refresh the page and try again.", "code": "liveness"},
            status=400,
        )

    try:
        image_bytes = face_service.image_bytes_from_data_url(face_image)
        pose_bytes = face_service.image_bytes_from_data_url(pose_image)
    except face_service.FaceError as error:
        return Response({"message": str(error), "code": "face"}, status=400)

    # Live check: real head turn between the two photos, same person in both
    try:
        face_service.check_liveness(image_bytes, pose_bytes)
    except face_service.FaceError as error:
        return Response({"message": str(error), "code": "liveness"}, status=400)
    except Exception as error:
        print("Face service error:", repr(error))
        return Response(
            {"message": "Face check is temporarily unavailable. Please try again in a minute."},
            status=503,
        )

    try:
        match = face_service.search_face(image_bytes)
    except face_service.FaceError as error:
        return Response({"message": str(error), "code": "face"}, status=400)
    except Exception as error:
        print("Face service error:", repr(error))
        return Response(
            {"message": "Face check is temporarily unavailable. Please try again in a minute."},
            status=503,
        )

    student = None
    if match:
        face_id, similarity = match
        student = Student.objects.filter(rekognition_face_id=face_id).first()

    if not student:
        return Response(
            {
                "message": "Face not recognised. If you have not registered yet, please register first.",
                "code": "not_registered",
            },
            status=400,
        )

    if AttendanceRecord.objects.filter(session=session, roll_number=student.roll_number).exists():
        return Response(
            {"message": f"Attendance already marked for {student.name} ({student.roll_number})."},
            status=400,
        )

    if device_id and AttendanceRecord.objects.filter(session=session, device_id=device_id).exists():
        return Response(
            {"message": "Attendance has already been submitted from this device."},
            status=400,
        )

    record = AttendanceRecord.objects.create(
        session=session,
        name=student.name,
        roll_number=student.roll_number,
        department=student.department,
        section=student.section,
        device_id=device_id,
    )

    return Response({
        "message": "Attendance Marked Successfully",
        "data": AttendanceRecordSerializer(record).data,
        "similarity": round(match[1], 1),
    })


# ===== FACULTY DASHBOARD APIs =====




@api_view(["GET"])
@permission_classes([IsAuthenticated])
def attendance_summary(request):
    """One entry per attendance session of the logged-in faculty, newest first."""

    sessions = (
        AttendanceSession.objects
        .filter(faculty=request.user)
        .annotate(student_count=Count("attendancerecord"))
        .order_by("-created_at")
    )

    now = timezone.now()
    summary = []

    for session in sessions:
        sections = (
            AttendanceRecord.objects
            .filter(session=session)
            .values("department", "section")
            .annotate(count=Count("id"))
            .order_by("department", "section")
        )

        summary.append({
            "session_id": session.id,
            "attendance_date": timezone.localtime(session.created_at).date().isoformat(),
            "started_at": session.created_at,
            "expires_at": session.expires_at,
            "is_active": session.is_active and session.expires_at > now,
            "student_count": session.student_count,
            "sections": [
                {
                    "department": row["department"],
                    "section": row["section"],
                    "count": row["count"],
                }
                for row in sections
            ],
        })

    return Response(summary)


def _faculty_session_or_404(request):
    session_id = request.GET.get("session_id")

    if not session_id:
        return None, Response({"message": "session_id is required"}, status=400)

    session = AttendanceSession.objects.filter(
        id=session_id,
        faculty=request.user
    ).first()

    if not session:
        return None, Response({"message": "Session not found"}, status=404)

    return session, None


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def attendance_list(request):
    """Students who marked attendance in one session."""

    session, error = _faculty_session_or_404(request)
    if error:
        return error

    records = AttendanceRecord.objects.filter(
        session=session
    ).order_by("attendance_time")

    serializer = AttendanceRecordSerializer(records, many=True)

    return Response(serializer.data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def export_excel(request):
    """CSV (opens in Excel) of one session's attendance."""

    session, error = _faculty_session_or_404(request)
    if error:
        return error

    records = AttendanceRecord.objects.filter(
        session=session
    ).order_by("attendance_time")

    started = timezone.localtime(session.created_at)

    response = HttpResponse(content_type="text/csv")
    filename = f"Attendance_Session{session.id}_{started.strftime('%Y-%m-%d_%H%M')}.csv"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'

    import csv
    writer = csv.writer(response)
    writer.writerow(["S.No", "Name", "Roll Number", "Department", "Section", "Attendance Time"])

    for index, record in enumerate(records, start=1):
        writer.writerow([
            index,
            record.name,
            record.roll_number,
            record.department,
            record.section,
            timezone.localtime(record.attendance_time).strftime("%d-%m-%Y %I:%M:%S %p")
        ])

    return response


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def end_session(request):

    sessions = AttendanceSession.objects.filter(
        faculty=request.user,
        is_active=True
    )

    for session in sessions:
        SessionFace.objects.filter(
            session=session
        ).delete()

    sessions.update(
        is_active=False
    )

    return Response({
        "message": "Session Ended Successfully"
    })

@api_view(["POST"])
def register_student(request):
    data = request.data
    face_image = data.get("face_image")
    roll_number = (data.get("roll_number") or "").strip()

    if not face_image:
        return Response({"message": "Face image is required"}, status=400)

    if not roll_number or not (data.get("name") or "").strip():
        return Response({"message": "Name and roll number are required"}, status=400)

    if Student.objects.filter(roll_number__iexact=roll_number).exists():
        return Response({"message": f"Roll number {roll_number} is already registered."}, status=400)

    face_id = None
    if face_service.is_enabled():
        try:
            image_bytes = face_service.image_bytes_from_data_url(face_image)

            # One person must not register under two roll numbers
            existing = face_service.search_face(image_bytes)
            if existing:
                other = Student.objects.filter(rekognition_face_id=existing[0]).first()
                if other:
                    return Response(
                        {"message": f"This face is already registered as {other.roll_number}."},
                        status=400,
                    )

            face_id = face_service.index_face(image_bytes, roll_number)
        except face_service.FaceError as error:
            return Response({"message": str(error)}, status=400)
        except Exception as error:
            print("Face service error:", repr(error))
            return Response(
                {"message": "Face check is temporarily unavailable. Please try again in a minute."},
                status=503,
            )

    try:
        upload_data = cloudinary.uploader.upload(face_image, folder="attendance_magic/students")
        face_image_url = upload_data.get("secure_url")
    except Exception as e:
        face_service.delete_faces([face_id]) if face_id else None
        return Response({"message": f"Cloudinary upload failed: {str(e)}"}, status=500)

    student_data = {
        "name": data.get("name"),
        "roll_number": roll_number,
        "department": data.get("department"),
        "section": data.get("section"),
        "face_image_url": face_image_url,
        "face_descriptor": data.get("face_descriptor"),
        "rekognition_face_id": face_id,
    }

    serializer = StudentSerializer(data=student_data)
    if serializer.is_valid():
        serializer.save()
        return Response({"message": "Student registered successfully", "data": serializer.data})

    if face_id:
        face_service.delete_faces([face_id])

    first_error = next(iter(serializer.errors.values()), ["Invalid details"])
    return Response(
        {"message": str(first_error[0]) if isinstance(first_error, list) else str(first_error),
         "errors": serializer.errors},
        status=400,
    )

@api_view(["GET"])
def get_students(request):
    roll_number = request.GET.get('roll_number')
    if roll_number:
        students = Student.objects.filter(roll_number__iexact=roll_number)
    else:
        students = Student.objects.all()
    serializer = StudentSerializer(students, many=True)
    return Response(serializer.data)