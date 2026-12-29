import base64
from io import BytesIO

import frappe
from frappe.tests.utils import FrappeTestCase
from PIL import Image

from sa3ed_app.api.ai_matcher import AIPersonMatcher
from sa3ed_app.utils.file_handler import save_image_attachment


class TestSecurityFixes(FrappeTestCase):
    def setUp(self):
        self.lost_person = frappe.get_doc({
            "doctype": "Lost Person",
            "first_name": "Test",
            "last_name": "Lost",
            "reporter_name": "Reporter",
            "birthdate": "2015-01-01",
            "gender": "Male",
            "lost_date": "2025-01-01",
            "phone_1": "000",
            "case_status": "Open"
        }).insert(ignore_permissions=True)
        self.found_person = frappe.get_doc({
            "doctype": "Found Person",
            "first_name": "Test",
            "last_name": "Found",
            "age": 10,
            "gender": "Male",
            "seen_date": "2025-01-02",
            "phone_1": "000",
            "case_status": "Seen"
        }).insert(ignore_permissions=True)
        frappe.set_user("Guest")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def upload(self, content):
        # the client claims it is a PNG, whatever the content really is
        return save_image_attachment(
            filedata={
                "file_data_obj": {"name": "poc.html", "type": "image/png", "size": 1},
                "pic_base64_image": "data:image/png;base64," + base64.b64encode(content).decode()
            },
            target_doctype="Lost Person",
            target_doctype_id=self.lost_person.name,
            max_size_in_mb=2,
            target_field="pic_preview",
            is_private=0
        )

    def test_html_upload_is_rejected(self):
        with self.assertRaisesRegex(frappe.ValidationError, "Invalid file type"):
            self.upload(b"<html><script>alert(1)</script></html>")

    def test_image_is_saved_with_safe_name(self):
        image = BytesIO()
        Image.new("RGB", (10, 10)).save(image, format="PNG")

        file_url = self.upload(image.getvalue())

        self.assertTrue(file_url.endswith(".png"))
        self.assertNotIn("poc", file_url)

    def test_guest_cannot_create_match(self):
        match = frappe.get_doc({
            "doctype": "People Match",
            "lost_person": self.lost_person.name,
            "found_person": self.found_person.name,
            "match_status": "Confirmed"
        })
        self.assertRaises(frappe.PermissionError, match.insert)

    def test_matcher_can_save_match_as_guest(self):
        match_id = AIPersonMatcher().create_people_match_record(
            self.lost_person.name, self.found_person.name, 0.9, 0, 1, 1
        )

        self.assertTrue(match_id)
        self.assertEqual(frappe.db.get_value("People Match", match_id, "match_status"), "Pending")