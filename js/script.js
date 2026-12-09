fetch("/api/dashboard")
    .then(response => response.json())
    .then(data => {
        const dashboard = data.dashboard;

        document.getElementById("totalStudents").innerText =
            dashboard.total_students;

        document.getElementById("totalAttendance").innerText =
            dashboard.total_attendance_records;

        document.getElementById("averageMarks").innerText =
            dashboard.average_marks;

        document.getElementById("above75").innerText =
            dashboard.students_above_75;

        document.getElementById("message").innerText =
            "Dashboard data loaded successfully!";
    })
    .catch(error => {
        document.getElementById("message").innerText =
            "Error loading dashboard data.";
        console.error(error);
    });