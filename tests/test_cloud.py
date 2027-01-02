import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app import create_app
from tests.accounts import ACCOUNTS


class CloudTests(unittest.TestCase):
    @patch.dict("os.environ", K_SERVICE="refunds-agent")
    def test_forwarded_https_login(self):
        with TemporaryDirectory() as tmp:
            client = create_app(Path(tmp)).test_client()
            host = "refunds-agent-123.asia-south1.run.app"
            headers = {"Host": host, "X-Forwarded-Proto": "https"}
            page = client.get("/", headers=headers)
            self.assertIn("Secure", page.headers["Set-Cookie"])
            email, password = ACCOUNTS["CU-1"]
            form = {
                "csrf": re.search(r'name="csrf" value="([^"]+)"', page.text)[1],
                "email": email,
                "password": password,
            }

            def login(origin):
                return client.post(
                    "/login", data=form, headers={**headers, "Origin": origin}
                ).status_code

            self.assertEqual(login("https://other.run.app"), 403)
            self.assertEqual(login("https://" + host), 303)
            self.assertIn("TH-1001", client.get("/", headers=headers).text)
