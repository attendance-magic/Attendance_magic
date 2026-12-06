"""
Add already-registered students to the AWS Rekognition face collection,
using the photo they uploaded at registration (Cloudinary URL).

Run once after setting up AWS:
    python manage.py index_student_faces

Options:
    --dry-run   only list who would be added
    --all       re-add everyone, replacing their current face in the collection
"""

import urllib.request

from django.core.management.base import BaseCommand, CommandError

from attendance import face_service
from attendance.models import Student


class Command(BaseCommand):
    help = "Add registered students' faces to the AWS Rekognition collection."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--all", action="store_true")

    def handle(self, *args, **options):
        if not face_service.is_enabled():
            raise CommandError(
                "AWS is not configured. Set AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY and AWS_REGION first."
            )

        students = Student.objects.exclude(face_image_url__isnull=True).exclude(face_image_url="")
        if not options["all"]:
            students = students.filter(rekognition_face_id__isnull=True)

        students = list(students.order_by("roll_number"))
        self.stdout.write(f"{len(students)} student(s) to add.")

        if options["dry_run"]:
            for student in students:
                self.stdout.write(f"  {student.roll_number}  {student.name}")
            return

        face_service.ensure_collection()
        added, failed = 0, []

        for student in students:
            try:
                with urllib.request.urlopen(student.face_image_url, timeout=30) as response:
                    image_bytes = face_service.image_bytes_from_data_url(response.read())

                old_face_id = student.rekognition_face_id
                student.rekognition_face_id = face_service.index_face(image_bytes, student.roll_number)
                student.save(update_fields=["rekognition_face_id"])
                if old_face_id:
                    face_service.delete_faces([old_face_id])

                added += 1
                self.stdout.write(self.style.SUCCESS(f"  added   {student.roll_number}  {student.name}"))
            except Exception as error:
                failed.append(student)
                self.stdout.write(self.style.ERROR(f"  FAILED  {student.roll_number}  {student.name}: {error}"))

        self.stdout.write(f"Done: {added} added, {len(failed)} failed.")
        if failed:
            self.stdout.write(
                "Students that failed must register again with a clear photo "
                "(delete their old registration in Django admin first)."
            )
