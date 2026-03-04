import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional

import jwt
from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    create_engine,
    func,
    select,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("CAMPUS_DATA_DIR", "/workspace/data/021/seed"))
DATABASE_URL = os.environ.get("CAMPUS_DATABASE_URL", f"sqlite:///{BASE_DIR / 'campus.db'}")

JWT_SECRET = os.environ.get("CAMPUS_JWT_SECRET", "dev-secret-key-change-me")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 24


class Base(DeclarativeBase):
    pass


class UserRole(str):
    ADMIN = "admin"
    TEACHER = "teacher"
    STUDENT = "student"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(128))
    role: Mapped[str] = mapped_column(
        Enum(UserRole.ADMIN, UserRole.TEACHER, UserRole.STUDENT, name="user_role"),
        index=True,
    )
    name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    teacher: Mapped[Optional["Teacher"]] = relationship(back_populates="user", uselist=False)
    student: Mapped[Optional["Student"]] = relationship(back_populates="user", uselist=False)


class Teacher(Base):
    __tablename__ = "teachers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    staff_no: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    department: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    user: Mapped[User] = relationship(back_populates="teacher")
    classes: Mapped[List["Class"]] = relationship(back_populates="teacher")


class Student(Base):
    __tablename__ = "students"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    student_no: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    grade: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    class_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    user: Mapped[User] = relationship(back_populates="student")
    enrollments: Mapped[List["Enrollment"]] = relationship(back_populates="student")


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128))
    credits: Mapped[int] = mapped_column(Integer, default=0)
    description: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    classes: Mapped[List["Class"]] = relationship(back_populates="course")


class Class(Base):
    __tablename__ = "classes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    teacher_id: Mapped[int] = mapped_column(ForeignKey("teachers.id", ondelete="SET NULL"))
    semester: Mapped[str] = mapped_column(String(32))
    schedule: Mapped[str] = mapped_column(String(256))
    capacity: Mapped[int] = mapped_column(Integer, default=0)

    course: Mapped[Course] = relationship(back_populates="classes")
    teacher: Mapped[Teacher] = relationship(back_populates="classes")
    enrollments: Mapped[List["Enrollment"]] = relationship(back_populates="class_")


class Enrollment(Base):
    __tablename__ = "enrollments"
    __table_args__ = (
        UniqueConstraint("class_id", "student_id", name="uq_enrollment_class_student"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"))
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    enrolled_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    class_: Mapped[Class] = relationship(back_populates="enrollments")
    student: Mapped[Student] = relationship(back_populates="enrollments")
    grade: Mapped[Optional["Grade"]] = relationship(back_populates="enrollment", uselist=False)


class Grade(Base):
    __tablename__ = "grades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    enrollment_id: Mapped[int] = mapped_column(ForeignKey("enrollments.id", ondelete="CASCADE"), unique=True)
    score: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    enrollment: Mapped[Enrollment] = relationship(back_populates="grade")


engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def hash_password(password: str) -> str:
    import hashlib

    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verify_password(password: str, password_hash: str) -> bool:
    return hash_password(password) == password_hash


def create_access_token(*, user: User) -> str:
    expire = datetime.utcnow() + timedelta(hours=JWT_EXPIRE_HOURS)
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role,
        "exp": expire,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


auth_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(auth_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    token = credentials.credentials
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")
    user = db.get(User, int(user_id))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


def require_role(*roles: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
        return user

    return dependency


class LoginRequest(BaseModel):
    username: str
    password: str


class UserInfo(BaseModel):
    id: int
    username: str
    role: str
    name: Optional[str] = None
    email: Optional[str] = None


class LoginResponse(BaseModel):
    token: str
    user: UserInfo


class CreateTeacherRequest(BaseModel):
    username: str
    password: str
    name: str
    staff_no: str
    department: Optional[str] = None
    email: Optional[str] = None


class TeacherOut(BaseModel):
    id: int
    username: str
    role: str
    name: Optional[str] = None
    staff_no: str
    department: Optional[str] = None
    email: Optional[str] = None


class CreateStudentRequest(BaseModel):
    username: str
    password: str
    name: str
    student_no: str
    grade: Optional[str] = None
    class_name: Optional[str] = None
    email: Optional[str] = None


class StudentOut(BaseModel):
    id: int
    username: str
    role: str
    name: Optional[str] = None
    student_no: str
    grade: Optional[str] = None
    class_name: Optional[str] = None
    email: Optional[str] = None


class CreateCourseRequest(BaseModel):
    code: str
    name: str
    credits: int = Field(ge=0, le=30)
    description: Optional[str] = None


class CourseOut(BaseModel):
    id: int
    code: str
    name: str
    credits: int
    description: Optional[str] = None


class CreateClassRequest(BaseModel):
    course_id: int
    teacher_id: int
    semester: str
    schedule: str
    capacity: int = Field(ge=0)


class ClassOut(BaseModel):
    id: int
    course_id: int
    teacher_id: int
    semester: str
    schedule: str
    capacity: int


class EnrollRequest(BaseModel):
    class_id: int


class EnrollmentOut(BaseModel):
    id: int
    class_id: int
    student_id: int
    enrolled_at: datetime


class GradeRequest(BaseModel):
    enrollment_id: int
    score: int = Field(ge=0, le=100)


class GradeOut(BaseModel):
    id: int
    enrollment_id: int
    score: int
    updated_at: datetime


class TimetableItem(BaseModel):
    class_id: int
    course_code: str
    course_name: str
    credits: int
    teacher_name: Optional[str]
    semester: str
    schedule: str


class StudentGradeItem(BaseModel):
    enrollment_id: int
    class_id: int
    course_code: str
    course_name: str
    semester: str
    score: Optional[int]


def seed_from_files(db: Session) -> None:
    if not DATA_DIR.exists():
        return

    users_path = DATA_DIR / "users.json"
    students_path = DATA_DIR / "students.json"
    teachers_path = DATA_DIR / "teachers.json"
    courses_path = DATA_DIR / "courses.json"
    classes_path = DATA_DIR / "classes.json"

    username_to_user: dict[str, User] = {}
    staffno_to_teacher: dict[str, Teacher] = {}
    code_to_course: dict[str, Course] = {}

    if users_path.exists():
        users_data = json.loads(users_path.read_text(encoding="utf-8"))
        for u in users_data:
            user = User(
                username=u["username"],
                password_hash=hash_password(u["password"]),
                role=u["role"],
                name=u.get("name"),
                email=u.get("email"),
            )
            db.add(user)
            db.flush()
            username_to_user[user.username] = user

    if teachers_path.exists():
        teachers_data = json.loads(teachers_path.read_text(encoding="utf-8"))
        for t in teachers_data:
            user = username_to_user.get(t["username"])
            if not user:
                continue
            teacher = Teacher(
                user_id=user.id,
                staff_no=t["staff_no"],
                department=t.get("department"),
            )
            db.add(teacher)
            db.flush()
            staffno_to_teacher[teacher.staff_no] = teacher

    if students_path.exists():
        students_data = json.loads(students_path.read_text(encoding="utf-8"))
        for s in students_data:
            user = username_to_user.get(s["username"])
            if not user:
                continue
            student = Student(
                user_id=user.id,
                student_no=s["student_no"],
                grade=s.get("grade"),
                class_name=s.get("class_name"),
            )
            db.add(student)
            db.flush()

    if courses_path.exists():
        courses_data = json.loads(courses_path.read_text(encoding="utf-8"))
        for c in courses_data:
            course = Course(
                code=c["code"],
                name=c["name"],
                credits=c.get("credits", 0),
                description=c.get("description"),
            )
            db.add(course)
            db.flush()
            code_to_course[course.code] = course

    if classes_path.exists():
        classes_data = json.loads(classes_path.read_text(encoding="utf-8"))
        for cl in classes_data:
            course = code_to_course.get(cl["course_code"])
            teacher = staffno_to_teacher.get(cl["teacher_staff_no"])
            if not course or not teacher:
                continue
            cls = Class(
                course_id=course.id,
                teacher_id=teacher.id,
                semester=cl["semester"],
                schedule=cl["schedule"],
                capacity=cl.get("capacity", 0),
            )
            db.add(cls)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        user_count = db.scalar(select(func.count()).select_from(User)) or 0
        if user_count == 0:
            seed_from_files(db)
        db.commit()
    finally:
        db.close()


app = FastAPI(title="Campus Management System API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.middleware("http")
async def add_api_prefix(request: Request, call_next):
    # Ensure that /api prefix is required for API routes while allowing static frontend on /
    path = request.scope.get("path", "")
    if not path.startswith("/api") and not path.startswith("/docs") and not path.startswith("/redoc"):
        return await call_next(request)
    response: Response = await call_next(request)
    return response


@app.post("/api/auth/login", response_model=LoginResponse)
def login(data: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    user = db.scalar(select(User).where(User.username == data.username))
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    token = create_access_token(user=user)
    user_info = UserInfo(id=user.id, username=user.username, role=user.role, name=user.name, email=user.email)
    return LoginResponse(token=token, user=user_info)


@app.get("/api/me", response_model=UserInfo)
def get_me(current: User = Depends(get_current_user)) -> UserInfo:
    return UserInfo(
        id=current.id,
        username=current.username,
        role=current.role,
        name=current.name,
        email=current.email,
    )


@app.put("/api/me", response_model=UserInfo)
def update_me(
    payload: UserInfo,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> UserInfo:
    current.name = payload.name
    current.email = payload.email
    db.add(current)
    db.commit()
    db.refresh(current)
    return UserInfo(
        id=current.id,
        username=current.username,
        role=current.role,
        name=current.name,
        email=current.email,
    )


@app.post("/api/teachers", response_model=TeacherOut)
def create_teacher(
    payload: CreateTeacherRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
) -> TeacherOut:
    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        role=UserRole.TEACHER,
        name=payload.name,
        email=payload.email,
    )
    teacher = Teacher(
        user=user,
        staff_no=payload.staff_no,
        department=payload.department,
    )
    db.add_all([user, teacher])
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Teacher username or staff_no already exists")
    db.refresh(user)
    db.refresh(teacher)
    return TeacherOut(
        id=teacher.id,
        username=user.username,
        role=user.role,
        name=user.name,
        staff_no=teacher.staff_no,
        department=teacher.department,
        email=user.email,
    )


@app.get("/api/teachers", response_model=List[TeacherOut])
def list_teachers(
    db: Session = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
) -> List[TeacherOut]:
    teachers = db.scalars(select(Teacher).join(Teacher.user)).all()
    return [
        TeacherOut(
            id=t.id,
            username=t.user.username,
            role=t.user.role,
            name=t.user.name,
            staff_no=t.staff_no,
            department=t.department,
            email=t.user.email,
        )
        for t in teachers
    ]


@app.post("/api/students", response_model=StudentOut)
def create_student(
    payload: CreateStudentRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
) -> StudentOut:
    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        role=UserRole.STUDENT,
        name=payload.name,
        email=payload.email,
    )
    student = Student(
        user=user,
        student_no=payload.student_no,
        grade=payload.grade,
        class_name=payload.class_name,
    )
    db.add_all([user, student])
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Student username or student_no already exists")
    db.refresh(user)
    db.refresh(student)
    return StudentOut(
        id=student.id,
        username=user.username,
        role=user.role,
        name=user.name,
        student_no=student.student_no,
        grade=student.grade,
        class_name=student.class_name,
        email=user.email,
    )


@app.get("/api/students", response_model=List[StudentOut])
def list_students(
    db: Session = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
) -> List[StudentOut]:
    students = db.scalars(select(Student).join(Student.user)).all()
    return [
        StudentOut(
            id=s.id,
            username=s.user.username,
            role=s.user.role,
            name=s.user.name,
            student_no=s.student_no,
            grade=s.grade,
            class_name=s.class_name,
            email=s.user.email,
        )
        for s in students
    ]


@app.post("/api/courses", response_model=CourseOut)
def create_course(
    payload: CreateCourseRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
) -> CourseOut:
    course = Course(
        code=payload.code,
        name=payload.name,
        credits=payload.credits,
        description=payload.description,
    )
    db.add(course)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Course code already exists")
    db.refresh(course)
    return CourseOut(
        id=course.id,
        code=course.code,
        name=course.name,
        credits=course.credits,
        description=course.description,
    )


@app.get("/api/courses", response_model=List[CourseOut])
def list_courses(
    db: Session = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
) -> List[CourseOut]:
    courses = db.scalars(select(Course)).all()
    return [
        CourseOut(
            id=c.id,
            code=c.code,
            name=c.name,
            credits=c.credits,
            description=c.description,
        )
        for c in courses
    ]


@app.post("/api/classes", response_model=ClassOut)
def create_class(
    payload: CreateClassRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
) -> ClassOut:
    course = db.get(Course, payload.course_id)
    teacher = db.get(Teacher, payload.teacher_id)
    if not course or not teacher:
        raise HTTPException(status_code=400, detail="Invalid course_id or teacher_id")
    cls = Class(
        course_id=course.id,
        teacher_id=teacher.id,
        semester=payload.semester,
        schedule=payload.schedule,
        capacity=payload.capacity,
    )
    db.add(cls)
    db.commit()
    db.refresh(cls)
    return ClassOut(
        id=cls.id,
        course_id=cls.course_id,
        teacher_id=cls.teacher_id,
        semester=cls.semester,
        schedule=cls.schedule,
        capacity=cls.capacity,
    )


@app.get("/api/classes", response_model=List[ClassOut])
def list_classes(
    db: Session = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
) -> List[ClassOut]:
    classes = db.scalars(select(Class)).all()
    return [
        ClassOut(
            id=cl.id,
            course_id=cl.course_id,
            teacher_id=cl.teacher_id,
            semester=cl.semester,
            schedule=cl.schedule,
            capacity=cl.capacity,
        )
        for cl in classes
    ]


def get_current_student(db: Session, user: User) -> Student:
    student = db.scalar(select(Student).where(Student.user_id == user.id))
    if not student:
        raise HTTPException(status_code=400, detail="Student profile not found")
    return student


def get_current_teacher(db: Session, user: User) -> Teacher:
    teacher = db.scalar(select(Teacher).where(Teacher.user_id == user.id))
    if not teacher:
        raise HTTPException(status_code=400, detail="Teacher profile not found")
    return teacher


@app.post("/api/enrollments", response_model=EnrollmentOut)
def create_enrollment(
    payload: EnrollRequest,
    db: Session = Depends(get_db),
    current: User = Depends(require_role(UserRole.STUDENT)),
) -> EnrollmentOut:
    student = get_current_student(db, current)
    cls = db.get(Class, payload.class_id)
    if not cls:
        raise HTTPException(status_code=404, detail="Class not found")

    existing = db.scalar(
        select(Enrollment).where(
            Enrollment.class_id == cls.id,
            Enrollment.student_id == student.id,
        )
    )
    if existing:
        return EnrollmentOut(
            id=existing.id,
            class_id=existing.class_id,
            student_id=existing.student_id,
            enrolled_at=existing.enrolled_at,
        )

    total_credits = 0
    for enr in db.scalars(
        select(Enrollment)
        .join(Enrollment.class_)
        .join(Class.course)
        .where(
            Enrollment.student_id == student.id,
            Class.semester == cls.semester,
        )
    ):
        total_credits += enr.class_.course.credits
    new_total = total_credits + cls.course.credits
    if new_total > 30:
        raise HTTPException(status_code=400, detail="Credit limit exceeded for this semester")

    enrollment = Enrollment(class_id=cls.id, student_id=student.id)
    db.add(enrollment)
    db.commit()
    db.refresh(enrollment)
    return EnrollmentOut(
        id=enrollment.id,
        class_id=enrollment.class_id,
        student_id=enrollment.student_id,
        enrolled_at=enrollment.enrolled_at,
    )


@app.post("/api/grades", response_model=GradeOut)
def record_grade(
    payload: GradeRequest,
    db: Session = Depends(get_db),
    current: User = Depends(require_role(UserRole.TEACHER)),
) -> GradeOut:
    teacher = get_current_teacher(db, current)
    enrollment = db.get(Enrollment, payload.enrollment_id)
    if not enrollment:
        raise HTTPException(status_code=404, detail="Enrollment not found")
    if enrollment.class_.teacher_id != teacher.id:
        raise HTTPException(status_code=403, detail="Cannot record grade for other teacher's class")

    grade = db.scalar(select(Grade).where(Grade.enrollment_id == enrollment.id))
    if grade:
        grade.score = payload.score
    else:
        grade = Grade(enrollment_id=enrollment.id, score=payload.score)
        db.add(grade)
    db.commit()
    db.refresh(grade)
    return GradeOut(
        id=grade.id,
        enrollment_id=grade.enrollment_id,
        score=grade.score,
        updated_at=grade.updated_at,
    )


@app.get("/api/timetable", response_model=List[TimetableItem])
def get_timetable(
    db: Session = Depends(get_db),
    current: User = Depends(require_role(UserRole.STUDENT)),
) -> List[TimetableItem]:
    student = get_current_student(db, current)
    enrollments = db.scalars(
        select(Enrollment)
        .join(Enrollment.class_)
        .join(Class.course)
        .join(Class.teacher)
        .join(Teacher.user)
        .where(Enrollment.student_id == student.id)
    ).all()
    items: List[TimetableItem] = []
    for enr in enrollments:
        cls = enr.class_
        course = cls.course
        teacher = cls.teacher
        items.append(
            TimetableItem(
                class_id=cls.id,
                course_code=course.code,
                course_name=course.name,
                credits=course.credits,
                teacher_name=teacher.user.name if teacher and teacher.user else None,
                semester=cls.semester,
                schedule=cls.schedule,
            )
        )
    return items


@app.get("/api/grades", response_model=List[StudentGradeItem])
def get_my_grades(
    db: Session = Depends(get_db),
    current: User = Depends(require_role(UserRole.STUDENT)),
) -> List[StudentGradeItem]:
    student = get_current_student(db, current)
    enrollments = db.scalars(
        select(Enrollment)
        .join(Enrollment.class_)
        .join(Class.course)
        .where(Enrollment.student_id == student.id)
    ).all()
    results: List[StudentGradeItem] = []
    for enr in enrollments:
        cls = enr.class_
        course = cls.course
        grade = enr.grade
        results.append(
            StudentGradeItem(
                enrollment_id=enr.id,
                class_id=cls.id,
                course_code=course.code,
                course_name=course.name,
                semester=cls.semester,
                score=grade.score if grade else None,
            )
        )
    return results


frontend_dir = BASE_DIR / "frontend"
if frontend_dir.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

