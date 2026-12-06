import resend
import os
from dotenv import load_dotenv
load_dotenv()

resend.api_key = os.getenv("RESEND_API_KEY")

r = resend.Emails.send({
  "from": "obligationwatch@resend.dev",
  "to": "dattasoham05@gmail.com",
  "subject": "Hello World",
  "html": "<p>Test test 123</strong>!</p>"
})
