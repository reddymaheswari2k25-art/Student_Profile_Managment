# Student Profile Management System — Prototype

A working prototype built from the project SRS (Communication → Planning → Modeling → Construction → Testing → Deployment).

## Features (mapped to the SRS)
- **Login & authentication** with hashed passwords and **role-based access** (Student, Faculty, HOD, Administrator); unauthorised pages show *Access denied*
- **Student:** login, view profile (personal, contact, academic details), update personal/contact information, change password
- **Faculty:** login, view student profiles, search/filter students, view academic and contact details
- **HOD:** everything faculty can do, limited to their own department, plus department dashboard and reports to monitor student information
- **Administrator:** add / update / delete student profiles, manage faculty, manage courses and departments, search students, generate and export (CSV / print) reports
- Duplicate Student IDs are rejected; all fields are validated (phone, email, DOB, academic year)

## Run on Windows
1. Extract this ZIP.
2. Open the `student_profile_system` folder in VS Code and open a Terminal there.
3. Run:
   ```powershell
   py -m venv .venv
   .venv\Scripts\Activate.ps1
   py -m pip install -r requirements.txt
   py app.py
   ```
4. Open http://127.0.0.1:5000

If PowerShell blocks virtual-environment activation, skip activation and run:
```powershell
py -m pip install --user -r requirements.txt
py app.py
```
(Mac/Linux: `python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt && python3 app.py`)

## Demo logins
| Role | Username | Password |
|---|---|---|
| Administrator | `admin` | `admin123` |
| Faculty | `faculty1` | `faculty123` |
| HOD (CSE) | `hod1` | `hod123` |
| Student | `101` | `student123` |

Students created by the admin log in with their Student ID and the default password `student123` (they can change it from *Change Password*).

## SRS test cases covered
| ID | Test case | Where |
|---|---|---|
| TC01 | Valid username/password → login successful | Login page |
| TC02 | Invalid password → error message | Login page |
| TC03 | Add student details → profile created | Admin → Students → Add |
| TC04 | Update student details → information updated | Admin → Students → Edit |
| TC05 | Delete student profile → record deleted | Admin → Students → Delete |
| TC06 | Search by ID → details displayed | Students → search box |
| TC07 | View student profile → correct profile | Students → View |
| TC08 | Duplicate student ID → error message | Admin → Add student with ID `101` |
| TC09 | Generate student report → report displayed | Admin/HOD → Reports |
| TC10 | Unauthorised access → access denied | e.g. log in as student and open `/students` |

## Notes
- Prototype stack is **Python Flask + SQLite** so it runs anywhere with one command. The SRS proposes Java (JSP/Servlets) + MySQL + Bootstrap for the final system; the screens, roles, data model and workflow here map directly onto that design.
- The SQLite database `student_profile.db` is created automatically beside `app.py` with sample data. Delete the file to reset the demo data.
- Replace `SECRET_KEY` in `app.py` before any real deployment.
