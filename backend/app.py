import os, sqlite3
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
BASE=os.path.dirname(os.path.abspath(__file__)); DB=os.environ.get('DATABASE_PATH',os.path.join(BASE,'instance','portal.db')); os.makedirs(os.path.dirname(DB),exist_ok=True)
app=Flask(__name__); app.secret_key=os.environ.get('SECRET_KEY','change-this-secret')
def connect():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def init_db():
 with connect() as c:
  c.executescript('CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,password TEXT NOT NULL,role TEXT NOT NULL); CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,title TEXT NOT NULL,location TEXT NOT NULL,kind TEXT,salary TEXT,description TEXT NOT NULL,skills TEXT,FOREIGN KEY(company_id) REFERENCES users(id)); CREATE TABLE IF NOT EXISTS applications(id INTEGER PRIMARY KEY,job_id INTEGER NOT NULL,student_id INTEGER NOT NULL,status TEXT DEFAULT "Submitted",created_at TEXT DEFAULT CURRENT_TIMESTAMP,UNIQUE(job_id,student_id),FOREIGN KEY(job_id) REFERENCES jobs(id),FOREIGN KEY(student_id) REFERENCES users(id));')
  if not c.execute('SELECT id FROM users WHERE email=?',('admin@campus.local',)).fetchone(): c.execute('INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)',('Portal Admin','admin@campus.local',generate_password_hash('Admin@12345'),'admin'))
  if not c.execute('SELECT id FROM users WHERE email=?',('careers@techcorp.local',)).fetchone():
   cur=c.execute('INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)',('TechCorp Careers','careers@techcorp.local',generate_password_hash('Company@123'),'company'))
   c.execute('INSERT INTO jobs(company_id,title,location,kind,salary,description,skills) VALUES(?,?,?,?,?,?,?)',(cur.lastrowid,'Graduate Software Engineer','Bengaluru','Full-time','₹6–8 LPA','Build reliable web products with an engineering team.','Python, SQL, Git'))
  c.commit()
def login_required(fn):
 @wraps(fn)
 def w(*a,**k):
  if not session.get('uid'): return redirect(url_for('login'))
  return fn(*a,**k)
 return w
def allow(*roles):
 def deco(fn):
  @wraps(fn)
  @login_required
  def w(*a,**k):
   if session.get('role') not in roles: abort(403)
   return fn(*a,**k)
  return w
 return deco
@app.context_processor
def ctx(): return {'current_user':session.get('name'),'current_role':session.get('role')}
@app.route('/')
def home():
 with connect() as c: jobs=c.execute('SELECT j.*,u.name company FROM jobs j JOIN users u ON u.id=j.company_id ORDER BY j.id DESC LIMIT 6').fetchall()
 return render_template('landing.html',jobs=jobs)
@app.route('/register',methods=['GET','POST'])
def register():
 if request.method=='POST':
  name=request.form.get('name','').strip(); email=request.form.get('email','').strip().lower(); pw=request.form.get('password',''); role=request.form.get('role','student')
  if not name or not email or len(pw)<8 or role not in ('student','company'): flash('Enter valid details. Password must be at least 8 characters.','danger')
  else:
   try:
    with connect() as c: c.execute('INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)',(name,email,generate_password_hash(pw),role)); c.commit()
    flash('Account created. Please sign in.','success'); return redirect(url_for('login'))
   except sqlite3.IntegrityError: flash('Email already registered.','danger')
 return render_template('auth.html',mode='register')
@app.route('/login',methods=['GET','POST'])
def login():
 if request.method=='POST':
  with connect() as c: u=c.execute('SELECT * FROM users WHERE email=?',(request.form.get('email','').lower().strip(),)).fetchone()
  if u and check_password_hash(u['password'],request.form.get('password','')): session.clear(); session.update(uid=u['id'],name=u['name'],role=u['role']); return redirect(url_for('dashboard'))
  flash('Incorrect email or password.','danger')
 return render_template('auth.html',mode='login')
@app.post('/logout')
@login_required
def logout(): session.clear(); return redirect(url_for('home'))
@app.route('/dashboard')
@login_required
def dashboard():
 role=session['role']
 with connect() as c:
  if role=='student':
   jobs=c.execute('SELECT j.*,u.name company,EXISTS(SELECT 1 FROM applications a WHERE a.job_id=j.id AND a.student_id=?) applied FROM jobs j JOIN users u ON u.id=j.company_id ORDER BY j.id DESC',(session['uid'],)).fetchall()
   apps=c.execute('SELECT a.*,j.title,u.name company FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=j.company_id WHERE a.student_id=? ORDER BY a.id DESC',(session['uid'],)).fetchall()
   stats={'Available roles':len(jobs),'Applications':len(apps),'Shortlisted':sum(x['status']=='Shortlisted' for x in apps)}
   return render_template('dashboard.html',role=role,jobs=jobs,apps=apps,stats=stats)
  if role=='company':
   jobs=c.execute('SELECT * FROM jobs WHERE company_id=?',(session['uid'],)).fetchall()
   applicants=c.execute('SELECT a.*,u.name student,j.title,u.email FROM applications a JOIN users u ON u.id=a.student_id JOIN jobs j ON j.id=a.job_id WHERE j.company_id=? ORDER BY a.id DESC',(session['uid'],)).fetchall()
   return render_template('dashboard.html',role=role,jobs=jobs,applicants=applicants,stats={'Published roles':len(jobs),'Applicants':len(applicants)})
  counts={x['role']:x['n'] for x in c.execute('SELECT role,COUNT(*) n FROM users GROUP BY role')}; stats={'Students':counts.get('student',0),'Companies':counts.get('company',0),'Jobs':c.execute('SELECT COUNT(*) FROM jobs').fetchone()[0],'Applications':c.execute('SELECT COUNT(*) FROM applications').fetchone()[0]}
  recent=c.execute('SELECT a.status,u.name student,j.title FROM applications a JOIN users u ON u.id=a.student_id JOIN jobs j ON j.id=a.job_id ORDER BY a.id DESC LIMIT 10').fetchall()
  return render_template('dashboard.html',role=role,stats=stats,recent=recent)
@app.post('/jobs')
@allow('company')
def post_job():
 v=[request.form.get(k,'').strip() for k in ('title','location','kind','salary','description','skills')]
 if not v[0] or not v[1] or not v[4]: flash('Title, location and description are required.','danger')
 else:
  with connect() as c: c.execute('INSERT INTO jobs(company_id,title,location,kind,salary,description,skills) VALUES(?,?,?,?,?,?,?)',(session['uid'],*v)); c.commit()
  flash('Opportunity published.','success')
 return redirect(url_for('dashboard'))
@app.post('/apply/<int:jid>')
@allow('student')
def apply(jid):
 try:
  with connect() as c: c.execute('INSERT INTO applications(job_id,student_id) VALUES(?,?)',(jid,session['uid'])); c.commit()
  flash('Application submitted.','success')
 except sqlite3.IntegrityError: flash('You have already applied.','warning')
 return redirect(url_for('dashboard'))
@app.post('/application/<int:aid>/status')
@allow('company','admin')
def status(aid):
 s=request.form.get('status')
 if s not in ('Submitted','Shortlisted','Rejected','Selected'): abort(400)
 with connect() as c:
  if session['role']=='admin': c.execute('UPDATE applications SET status=? WHERE id=?',(s,aid))
  else: c.execute('UPDATE applications SET status=? WHERE id=? AND job_id IN (SELECT id FROM jobs WHERE company_id=?)',(s,aid,session['uid']))
  c.commit()
 flash('Application status updated.','success'); return redirect(url_for('dashboard'))
@app.get('/health')
def health(): return {'status':'healthy','service':'CampusPilot'},200
@app.errorhandler(403)
def forbidden(e): return render_template('error.html',code=403,message='Access denied for this account.'),403
init_db()
if __name__=='__main__': app.run(host='0.0.0.0',port=5000)
