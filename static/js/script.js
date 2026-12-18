// ============================================================================
// Hospital Management & Health Report Tracking System - Client Scripts
// ============================================================================

document.addEventListener("DOMContentLoaded", function () {
    // 0. Light / Dark Theme Toggle with Persistence
    const themeToggle = document.getElementById("themeToggle");
    const themeToggleIcon = document.getElementById("themeToggleIcon");
    const themeToggleLabel = document.getElementById("themeToggleLabel");

    function syncThemeUI(theme) {
        const isDark = theme === "dark";
        document.documentElement.setAttribute("data-bs-theme", theme);
        if (themeToggle) {
            themeToggle.setAttribute("aria-pressed", String(isDark));
            themeToggle.setAttribute("title", isDark ? "Switch to Light mode" : "Switch to Dark mode");
        }
        if (themeToggleIcon) {
            themeToggleIcon.className = isDark ? "bi bi-sun-fill" : "bi bi-moon-stars-fill";
        }
        if (themeToggleLabel) {
            themeToggleLabel.textContent = isDark ? "Light" : "Dark";
        }
    }

    syncThemeUI(document.documentElement.getAttribute("data-bs-theme") === "dark" ? "dark" : "light");

    if (themeToggle) {
        themeToggle.addEventListener("click", function () {
            const current = document.documentElement.getAttribute("data-bs-theme") === "dark" ? "dark" : "light";
            const next = current === "dark" ? "light" : "dark";
            try {
                localStorage.setItem("hms-theme", next);
            } catch (e) {}
            syncThemeUI(next);
        });
    }

    // 1. Mobile Sidebar Drawer + Backdrop Control
    const sidebarToggle = document.getElementById("sidebarToggle");
    const mobileNavMenuBtn = document.getElementById("mobileNavMenuBtn");
    const sidebarClose = document.getElementById("sidebarClose");
    const sidebar = document.getElementById("hmsSidebar");
    const backdrop = document.getElementById("hmsSidebarBackdrop");

    function openSidebar() {
        if (!sidebar) return;
        sidebar.classList.add("show");
        if (backdrop) backdrop.classList.add("show");
        document.body.style.overflow = "hidden";
    }

    function closeSidebar() {
        if (!sidebar) return;
        sidebar.classList.remove("show");
        if (backdrop) backdrop.classList.remove("show");
        document.body.style.overflow = "";
    }

    if (sidebarToggle) {
        sidebarToggle.addEventListener("click", function () {
            if (sidebar && sidebar.classList.contains("show")) {
                closeSidebar();
            } else {
                openSidebar();
            }
        });
    }

    if (mobileNavMenuBtn) {
        mobileNavMenuBtn.addEventListener("click", openSidebar);
    }

    if (sidebarClose) {
        sidebarClose.addEventListener("click", closeSidebar);
    }

    if (backdrop) {
        backdrop.addEventListener("click", closeSidebar);
    }

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            closeSidebar();
        }
    });

    if (sidebar) {
        sidebar.querySelectorAll(".nav-link").forEach(function (link) {
            link.addEventListener("click", function () {
                if (window.innerWidth < 992) {
                    closeSidebar();
                }
            });
        });
    }

    // 2. Patient Registration Password Confirmation Validation
    const registerForm = document.getElementById("registerForm");
    if (registerForm) {
        registerForm.addEventListener("submit", function (event) {
            const password = document.getElementById("password").value;
            const confirmPassword = document.getElementById("confirm_password").value;
            if (password.length < 6) {
                event.preventDefault();
                alert("Password must be at least 6 characters long.");
                return;
            }
            if (password !== confirmPassword) {
                event.preventDefault();
                alert("Passwords do not match. Please re-enter carefully.");
            }
        });
    }

    // 3. Health Report PDF Extension Validation on Upload Form
    const uploadForm = document.getElementById("uploadReportForm");
    if (uploadForm) {
        uploadForm.addEventListener("submit", function (event) {
            const fileInput = document.getElementById("report_file");
            if (fileInput && fileInput.files.length > 0) {
                const file = fileInput.files[0];
                const fileName = file.name.toLowerCase();
                if (!fileName.endsWith(".pdf")) {
                    event.preventDefault();
                    alert("Only PDF (.pdf) files are allowed for health reports.");
                    return;
                }
                const maxBytes = 16 * 1024 * 1024;
                if (file.size > maxBytes) {
                    event.preventDefault();
                    alert("File size exceeds 16 MB limit.");
                }
            }
        });
    }

    // 4. Confirm Delete Actions
    const deleteForms = document.querySelectorAll(".confirm-delete");
    deleteForms.forEach(function (form) {
        form.addEventListener("submit", function (event) {
            const message = form.getAttribute("data-confirm") || "Are you sure you want to delete this record?";
            if (!confirm(message)) {
                event.preventDefault();
            }
        });
    });

    // 5. Auto-fill Demo Credentials on Login Page
    const demoButtons = document.querySelectorAll(".demo-fill-btn");
    demoButtons.forEach(function (btn) {
        btn.addEventListener("click", function () {
            if (btn.getAttribute("data-target") === "admin") {
                const adminUser = document.getElementById("adminUsername");
                const adminPass = document.getElementById("adminPassword");
                if (adminUser && adminPass) {
                    adminUser.value = btn.getAttribute("data-username");
                    adminPass.value = btn.getAttribute("data-password");
                }
                return;
            }
            const usernameInput = document.getElementById("loginUsername");
            const passwordInput = document.getElementById("loginPassword");
            const roleSelect = document.getElementById("loginRole");
            if (usernameInput && passwordInput) {
                usernameInput.value = btn.getAttribute("data-username");
                passwordInput.value = btn.getAttribute("data-password");
            }
            if (roleSelect) {
                roleSelect.value = btn.getAttribute("data-role");
            }
        });
    });

    // 6. Password Visibility Eye Toggle for All Password Inputs
    document.querySelectorAll('input[type="password"]').forEach(function (input) {
        if (input.closest(".hms-password-wrapper")) return;

        const wrapper = document.createElement("div");
        wrapper.className = "hms-password-wrapper";
        input.parentNode.insertBefore(wrapper, input);
        wrapper.appendChild(input);

        const toggleBtn = document.createElement("button");
        toggleBtn.type = "button";
        toggleBtn.className = "hms-password-toggle";
        toggleBtn.setAttribute("aria-label", "Show password");
        toggleBtn.setAttribute("aria-pressed", "false");
        toggleBtn.setAttribute("title", "Show password");
        toggleBtn.innerHTML = '<i class="bi bi-eye"></i>';

        toggleBtn.addEventListener("click", function () {
            const isHidden = input.type === "password";
            input.type = isHidden ? "text" : "password";
            toggleBtn.setAttribute("aria-label", isHidden ? "Hide password" : "Show password");
            toggleBtn.setAttribute("title", isHidden ? "Hide password" : "Show password");
            toggleBtn.setAttribute("aria-pressed", String(isHidden));
            toggleBtn.innerHTML = isHidden ? '<i class="bi bi-eye-slash"></i>' : '<i class="bi bi-eye"></i>';
        });

        wrapper.appendChild(toggleBtn);
    });
});
