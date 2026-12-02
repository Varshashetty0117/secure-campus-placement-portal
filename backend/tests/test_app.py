import os,tempfile,unittest
os.environ['DATABASE_PATH']=os.path.join(tempfile.gettempdir(),'campuspilot_test.db')
from app import app
class PortalTests(unittest.TestCase):
 def setUp(self): app.config['TESTING']=True; self.client=app.test_client()
 def test_health(self):
  r=self.client.get('/health'); self.assertEqual(r.status_code,200); self.assertEqual(r.json['status'],'healthy')
 def test_home(self): self.assertEqual(self.client.get('/').status_code,200)
 def test_login_page(self): self.assertEqual(self.client.get('/login').status_code,200)
if __name__=='__main__': unittest.main()
