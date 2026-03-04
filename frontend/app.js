const API_BASE = "/api";

let currentUser = null;
let authToken = "";

function setMessage(key, text, isError = false) {
  const el =
    document.querySelector(`.message[data-msg="${key}"]`) ||
    document.getElementById(key + "-message");
  if (!el) return;
  el.textContent = text;
  el.classList.toggle("error", !!isError);
}

async function api(path, options = {}) {
  const headers = Object.assign(
    { "Content-Type": "application/json" },
    options.headers || {},
  );
  if (authToken) {
    headers["Authorization"] = "Bearer " + authToken;
  }
  const res = await fetch(API_BASE + path, {
    ...options,
    headers,
  });
  let data = null;
  try {
    data = await res.json();
  } catch (e) {
    data = null;
  }
  if (!res.ok) {
    throw new Error((data && data.detail) || "请求失败");
  }
  return data;
}

function updateUserInfo() {
  const el = document.getElementById("user-info");
  if (!currentUser) {
    el.textContent = "未登录";
  } else {
    el.textContent = `${currentUser.name || currentUser.username} (${currentUser.role})`;
  }
}

function switchView(view) {
  document
    .querySelectorAll(".view")
    .forEach((v) => v.classList.toggle("active", v.id === "view-" + view));
  document
    .querySelectorAll(".nav-btn")
    .forEach((btn) =>
      btn.classList.toggle("active", btn.dataset.view === view),
    );
}

function initNav() {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const view = btn.dataset.view;
      switchView(view);
    });
  });
}

function initLogin() {
  const form = document.getElementById("login-form");
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    setMessage("login", "");
    const formData = new FormData(form);
    const payload = {
      username: formData.get("username"),
      password: formData.get("password"),
    };
    try {
      const data = await api("/auth/login", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      authToken = data.token;
      currentUser = data.user;
      updateUserInfo();
      setMessage("login", "登录成功");
    } catch (err) {
      setMessage("login", err.message, true);
    }
  });
}

function bindForm(id, path, msgKey) {
  const form = document.getElementById(id);
  if (!form) return;
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    setMessage(msgKey, "");
    const formData = new FormData(form);
    const payload = {};
    formData.forEach((v, k) => {
      if (v !== "") {
        payload[k] = isNaN(v) ? v : Number(v);
      }
    });
    try {
      const data = await api(path, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setMessage(
        msgKey,
        "成功: " + (data.id != null ? `ID = ${data.id}` : JSON.stringify(data)),
      );
      if (msgKey === "create-class" && data.id != null) {
        const enrollForm = document.getElementById("form-enroll");
        if (enrollForm) {
          enrollForm.querySelector('input[name="class_id"]').value = data.id;
        }
      }
      if (msgKey === "enroll" && data.id != null) {
        const gradeForm = document.getElementById("form-record-grade");
        if (gradeForm) {
          gradeForm.querySelector('input[name="enrollment_id"]').value = data.id;
        }
      }
    } catch (err) {
      setMessage(msgKey, err.message, true);
    }
  });
}

function initStudentActions() {
  const btnTimetable = document.getElementById("btn-load-timetable");
  const outTimetable = document.getElementById("timetable-output");
  btnTimetable.addEventListener("click", async () => {
    outTimetable.textContent = "";
    try {
      const data = await api("/timetable");
      outTimetable.textContent = JSON.stringify(data, null, 2);
    } catch (err) {
      outTimetable.textContent = "错误: " + err.message;
    }
  });

  const btnGrades = document.getElementById("btn-load-grades");
  const outGrades = document.getElementById("grades-output");
  btnGrades.addEventListener("click", async () => {
    outGrades.textContent = "";
    try {
      const data = await api("/grades");
      outGrades.textContent = JSON.stringify(data, null, 2);
    } catch (err) {
      outGrades.textContent = "错误: " + err.message;
    }
  });
}

async function autoFillClassTeacherIds() {
  try {
    const teachers = await api("/teachers");
    const teacher = teachers.find((t) => t.staff_no === "T2001") || teachers[0];
    const courses = await api("/courses");
    const course = courses.find((c) => c.code === "PHY101") || courses[0];
    const form = document.getElementById("form-create-class");
    if (form && teacher && course) {
      form.querySelector('input[name="teacher_id"]').value = teacher.id;
      form.querySelector('input[name="course_id"]').value = course.id;
    }
  } catch {
    // ignore
  }
}

function initAdminAutoFill() {
  const form = document.getElementById("form-create-class");
  form.addEventListener("focusin", () => {
    autoFillClassTeacherIds();
  });
}

function init() {
  initNav();
  initLogin();
  bindForm("form-create-teacher", "/teachers", "create-teacher");
  bindForm("form-create-student", "/students", "create-student");
  bindForm("form-create-course", "/courses", "create-course");
  bindForm("form-create-class", "/classes", "create-class");
  bindForm("form-enroll", "/enrollments", "enroll");
  bindForm("form-record-grade", "/grades", "record-grade");
  initStudentActions();
  initAdminAutoFill();
  updateUserInfo();
}

document.addEventListener("DOMContentLoaded", init);

