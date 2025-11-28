// Stripe (modo prueba)
const stripe = Stripe('pk_test_51SYO4I...ejbttRn'); // tu publishable key


document.addEventListener('DOMContentLoaded', () => {
    

    // Referencias
    // Cliente Stripe usando la clave pública
    
    const publicHeader = document.getElementById('public-header');
    const publicMain = document.getElementById('public-main');
    const dashboardContainer = document.getElementById('dashboard-container');
    const authModal = new bootstrap.Modal(document.getElementById('authModal')); 

    const loginForm = document.getElementById('loginForm');
    const registerForm = document.getElementById('registerForm');
    const logoutButton = document.getElementById('logout-button');

    const newsListArea = document.getElementById('news-list-area');
    const reportsArea = document.getElementById('reports-area');
    const accountPlansArea = document.getElementById('account-plans-area');
    const aiMetricsArea = document.getElementById('ai-metrics-area');
    const socialNewsArea = document.getElementById('social-news-area');
    const adminArea = document.getElementById('admin-area');

    const adminForm = document.getElementById('admin-create-form');
    const adminFeedback = document.getElementById('admin-feedback');
    const adminRemoveForm = document.getElementById('admin-remove-form');
    const adminRemoveFeedback = document.getElementById('admin-remove-feedback');
    const btnPlanVip = document.getElementById('btn-plan-vip');
    const btnPlanPlatinum = document.getElementById('btn-plan-platinum');
    const stripe = Stripe("pk_test_51SYO4IF7uFEbR7kbofKqIqMJzTpBixu1o5mKXNfHFJ1VrLP585V8DuvvOL3RFPVNxSwG84VNrfAaOqYUSo4SIvL400JejbttRn");

    const btnVip = document.getElementById('btn-plan-vip');
    const btnPlatinum = document.getElementById('btn-plan-platinum');

    if (btnVip) {
        btnVip.addEventListener('click', async () => {
            const res = await fetch('/create_checkout_session', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({ plan: "VIP" })
            });
            const data = await res.json();
            if (data.url) {
                window.location.href = data.url;
            }
        });
    }

    if (btnPlatinum) {
        btnPlatinum.addEventListener('click', async () => {
            const res = await fetch('/create_checkout_session', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({ plan: "PLATINUM" })
            });
            const data = await res.json();
            if (data.url) {
                window.location.href = data.url;
            }
        });
    }


if (adminRemoveForm) {
    adminRemoveForm.addEventListener('submit', async (e) => {
        e.preventDefault();

        const email = document.getElementById('admin-remove-email').value.trim();

        const res = await fetch('/api/remove_admin', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ email })
        });

        const data = await res.json();

        adminRemoveFeedback.textContent = data.message;
        adminRemoveFeedback.style.display = "block";

        if (data.success) {
            adminRemoveFeedback.className = 'fw-bold text-success';
        } else {
            adminRemoveFeedback.className = 'fw-bold text-danger';
        }
    });
}


if (adminForm) {
    adminForm.addEventListener('submit', async (e) => {
        e.preventDefault();

        const email = document.getElementById('admin-email-target').value.trim();

        const res = await fetch('/api/make_admin', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ email })
        });

        const data = await res.json();

        adminFeedback.textContent = data.message;
        adminFeedback.style.display = "block";

        if (data.success) {
            adminFeedback.className = 'fw-bold text-success';
        } else {
            adminFeedback.className = 'fw-bold text-danger';
        }
    });
}


    // --- AUTENTICACIÓN ROBUSTA ---
    async function handleAuth(e, type) {
    e.preventDefault();
    let email, password, endpoint;

    if (type === 'login') {
        email = document.getElementById('login-email').value;
        password = document.getElementById('login-pass').value;
        endpoint = '/login';
    } else {
        email = document.getElementById('reg-email').value;
        password = document.getElementById('reg-pass').value;
        endpoint = '/register';
    }

    try {
        const res = await fetch(endpoint, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ email, password })
        });
        const data = await res.json();
        console.log('LOGIN_RESPONSE', data);

        if (data.success) {
            alert(data.message);
            authModal.hide();
            if (type === 'login') {
                await checkSession();   // 🔥 refresca rol + plan desde backend
            }
        } else {
            alert(data.message);
        }
    } catch (error) {
        console.error(error);
        alert('Error de servidor.');
    }
}


    function toggleView(isLoggedIn) {
        if (isLoggedIn) {
            publicHeader.classList.add('d-none');
            publicMain.classList.add('d-none');
            dashboardContainer.classList.remove('d-none');
            setActiveView(newsListArea);
        } else {
            publicHeader.classList.remove('d-none');
            publicMain.classList.remove('d-none');
            dashboardContainer.classList.add('d-none');
        }
    }



async function checkSession() {
    try {
        const res = await fetch('/api/session');
        const data = await res.json();

        if (data.logged_in) {
            // Mostrar dashboard / ocultar landing
            toggleView(true);

            // =========================
            //  PLAN (STANDARD / VIP / PLATINUM)
            // =========================
            const badge = document.getElementById('subscription-badge');
            const rawPlan = (data.plan || 'STANDARD').toUpperCase();

            if (badge) {
                // Clases según plan
                let classes = 'p-3 rounded shadow w-75 ';
                if (rawPlan === 'VIP') {
                    classes += 'bg-warning text-dark';
                } else if (rawPlan === 'PLATINUM') {
                    classes += 'bg-info text-white';
                } else {
                    classes += 'bg-secondary text-white';
                }

                badge.className = classes;
                badge.innerHTML = `<h3 class="m-0 fw-bold">CUENTA ${rawPlan}</h3>`;
            }

            // =========================
            //  ROL (USUARIO / ADMIN / SUPERADMIN)
            // =========================
            const roleBadge = document.getElementById('role-badge');
            const role = data.role || 'user';

            if (roleBadge) {
                let label = 'USUARIO';
                let cls = 'badge ms-2 px-3 py-2 rounded-pill fw-bold bg-secondary';

                if (role === 'admin') {
                    label = 'ADMIN';
                    cls = 'badge ms-2 px-3 py-2 rounded-pill fw-bold bg-danger';
                } else if (role === 'superadmin') {
                    label = 'SUPERADMIN';
                    cls = 'badge ms-2 px-3 py-2 rounded-pill fw-bold bg-dark';
                }

                roleBadge.textContent = label;
                roleBadge.className = cls;
            }

            // Panel de administración SOLO superadmin
            const adminPanelLink = document.getElementById('admin-panel-link');
            if (adminPanelLink) {
                if (role === 'superadmin') {
                    adminPanelLink.classList.remove('d-none');
                } else {
                    adminPanelLink.classList.add('d-none');
                }
            }

            // ⭐ Pestaña "Cuenta" SOLO para usuario estándar
            const accountLink = document.getElementById('account-link');
            if (accountLink) {
                if (role === 'user') {
                    accountLink.classList.remove('d-none');
                } else {
                    accountLink.classList.add('d-none');
                }
            }

        } else {
            // No logueado → mostrar landing, ocultar dashboard
            toggleView(false);
        }
    } catch (e) {
        console.error('Error en checkSession', e);
        toggleView(false);
    }
}





    // --- NAVEGACIÓN ---
    function setActiveView(activeArea) {
    // Oculta todas las secciones
    [newsListArea, reportsArea, accountPlansArea, aiMetricsArea, socialNewsArea, adminArea]
        .forEach(el => el.classList.add('d-none'));

    // Muestra la que toque
    activeArea.classList.remove('d-none');

    // Cargar contenido según la vista
    if (activeArea === newsListArea) {
        loadNews();              // 🔥 ahora sí llama al backend /api/news
    }
    if (activeArea === reportsArea) {
        loadCharts();
    }
    if (activeArea === socialNewsArea) {
        loadSocialNews();
    }
    if (activeArea === aiMetricsArea) {
        loadAICharts();
    }
}



    document.getElementById('news-index-link').addEventListener('click', (e) => { e.preventDefault(); setActiveView(newsListArea); });
    document.getElementById('social-news-link').addEventListener('click', (e) => { e.preventDefault(); setActiveView(socialNewsArea); });
    document.getElementById('reports-link').addEventListener('click', (e) => { e.preventDefault(); setActiveView(reportsArea); });
    document.getElementById('ai-link').addEventListener('click', (e) => { e.preventDefault(); setActiveView(aiMetricsArea); });
    document.getElementById('account-link').addEventListener('click', (e) => { e.preventDefault(); setActiveView(accountPlansArea); });

    const myNewspapersLink = document.getElementById('my-newspapers-link');
    const myNewspapersArea = document.getElementById('my-newspapers-area');

    if (myNewspapersLink) {
        myNewspapersLink.addEventListener('click', (e) => {
            e.preventDefault();
            setActiveView(myNewspapersArea);
        });
    }
 
    // ================================
//  "MIS PERIÓDICOS" (USUARIO)
// ================================
const userNpForm = document.getElementById('user-add-newspaper-form');
if (userNpForm) {
    userNpForm.addEventListener('submit', async (e) => {
        e.preventDefault();

        const nameInput = document.getElementById('user-np-name');
        const urlInput  = document.getElementById('user-np-url');
        const feedback  = document.getElementById('user-np-feedback');

        const name = nameInput.value.trim();
        const base_url = urlInput.value.trim();

        feedback.textContent = "Guardando periódico...";
        feedback.className = "mt-3 fw-bold text-muted";

        try {
            const res = await fetch('/api/add_newspaper', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ name, base_url })
            });

            const data = await res.json();

            if (data.success) {
                feedback.textContent = data.message;
                feedback.className = "mt-3 fw-bold text-success";
                nameInput.value = "";
                urlInput.value = "";
            } else {
                feedback.textContent = data.message || "No se pudo guardar.";
                feedback.className = "mt-3 fw-bold text-danger";
            }
        } catch (err) {
            feedback.textContent = "Error en el servidor.";
            feedback.className = "mt-3 fw-bold text-danger";
        }
    });
}



    // ================================
//   CREAR NUEVO PERIÓDICO
// ================================
    const npForm = document.getElementById("add-newspaper-form");
    if (npForm) {
        npForm.addEventListener("submit", async (e) => {
            e.preventDefault();

            const name = document.getElementById("np-name").value.trim();
            const base_url = document.getElementById("np-url").value.trim();
            const feedback = document.getElementById("np-feedback");

            feedback.textContent = "Guardando...";
            feedback.classList.remove("text-success", "text-danger");

            try {
                const res = await fetch("/api/add_newspaper", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ name, base_url })
                });

                const data = await res.json();

                if (data.success) {
                    feedback.textContent = data.message;
                    feedback.classList.add("text-success");

                    // Reset del formulario
                    document.getElementById("np-name").value = "";
                    document.getElementById("np-url").value = "";
                } else {
                    feedback.textContent = data.message;
                    feedback.classList.add("text-danger");
                }

            } catch (err) {
                feedback.textContent = "Error en el servidor.";
                feedback.classList.add("text-danger");
            }
        });
    }


    const adminLink = document.getElementById('admin-link');
        if (adminLink) {
        adminLink.addEventListener('click', (e) => {
            e.preventDefault();
            setActiveView(adminArea);
        });
}

    // --- FUNCIONES DE CARGA Y GRÁFICOS (Mantenemos lógica previa simplificada) ---
    let chartInstances = {};
    
    // Noticias
    async function loadNews(page = 1) {
    try {
        const res = await fetch(`/api/news?page=${page}`);
        const data = await res.json();
        newsListArea.innerHTML = '';

        data.news.forEach(n => {
            let badge = n.sentiment === 'Positivo'
                ? 'bg-success'
                : n.sentiment === 'Negativo'
                    ? 'bg-danger'
                    : 'bg-secondary';

            newsListArea.innerHTML += `
                <div class="card mb-3 shadow-sm">
                    <div class="row g-0">
                        <div class="col-md-3">
                            <img src="${n.image}"
                                 alt="imagen noticia"
                                 class="img-fluid rounded-start w-100 h-100 object-fit-cover">
                        </div>

                        <div class="col-md-9">
                            <div class="card-body">
                                <h5 class="text-primary">
                                    <a href="${n.url}"
                                       target="_blank"
                                       class="text-decoration-none">
                                        ${n.title}
                                    </a>
                                    <span class="badge ${badge} ms-2">${n.sentiment}</span>
                                </h5>

                                <p class="card-text">${n.summary}</p>

                                <p class="card-text">
                                    <small class="text-muted">
                                        ${n.author || 'Redacción'} • ${n.date}
                                    </small>
                                </p>
                            </div>
                        </div>
                    </div>
                </div>`;
        });

        // PAGINACIÓN
        newsListArea.innerHTML += `
            <div class="mt-3 d-flex justify-content-between">
                <button class="btn btn-sm btn-primary"
                        onclick="loadNews(${data.current_page - 1})"
                        ${!data.has_prev ? 'disabled' : ''}>
                    ◀ Anterior
                </button>

                <button class="btn btn-sm btn-primary"
                        onclick="loadNews(${data.current_page + 1})"
                        ${!data.has_next ? 'disabled' : ''}>
                    Siguiente ▶
                </button>
            </div>
        `;

    } catch (e) {
        console.error(e);
    }
    }
    window.loadNews = loadNews;


    // Redes
    async function loadSocialNews() {
        const div = document.getElementById('social-content-list');
        div.innerHTML = '<div class="spinner-border text-info"></div> Cargando...';
        try {
            const res = await fetch('/api/social_news');
            const data = await res.json();
            div.innerHTML = '';
            data.social_news.forEach(post => {
                div.innerHTML += `<div class="col-md-6 mb-3"><div class="card border-info"><div class="card-body"><h5 class="text-info">${post.title}</h5><p>${post.summary}</p><a href="${post.url}" target="_blank">Ver</a></div></div></div>`;
            });
        } catch(e) { div.innerHTML = 'Error cargando redes.'; }
    }

    // Gráficos y Pagos (Recuperamos lógica de UI update)
   // --- PAGOS STRIPE ---
// Botones de compra (asegúrate que tengan data-plan="VIP" o data-plan="PLATINUM")
    document
    .querySelectorAll('#account-plans-area [data-plan]')
    .forEach(btn => {
        btn.addEventListener('click', async () => {
        const plan = btn.getAttribute('data-plan');

        try {
            const res = await fetch('/create_checkout_session', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ plan })
            });
            const data = await res.json();

            if (!data.success || !data.url) {
            alert(data.message || 'Error creando pago');
            return;
            }

            // Redirigir a Stripe Checkout
            window.location.href = data.url;
        } catch (err) {
            console.error(err);
            alert('Error de red. Intenta de nuevo.');
        }
        });
    });

    
    // Descargas
    const btnDownload = document.getElementById('btn-download-csv');
    if(btnDownload) {
        btnDownload.addEventListener('click', () => {
             const k = document.getElementById('filter-keyword').value;
             window.location.href = `/api/export?keyword=${k}&t=${Date.now()}`;
        });
    }
    
    // Gráficos (Simplificado)
    function loadCharts() {
    fetch('/api/stats')
        .then(res => res.json())
        .then(data => {
            console.log('STATS_RESPONSE', data);

            // 1) Contador total
            const totalEl = document.getElementById('total-news-count');
            if (totalEl) {
                totalEl.textContent = data.total || 0;
            }

            // ==========================
            // 2) Gráfico por FUENTE (autor)
            // ==========================
            const ctxSources = document.getElementById('sourcesChart');
            if (ctxSources) {
                if (chartInstances.sources) {
                    chartInstances.sources.destroy();
                }

                const srcLabels = (data.sources && data.sources.labels) || [];
                const srcValues = (data.sources && data.sources.data) || [];

                if (srcLabels.length > 0) {
                    chartInstances.sources = new Chart(ctxSources, {
                        type: 'bar',
                        data: {
                            labels: srcLabels,
                            datasets: [{
                                label: 'Noticias por fuente',
                                data: srcValues
                            }]
                        },
                        options: {
                            responsive: true,
                            maintainAspectRatio: false,
                            scales: {
                                y: { beginAtZero: true }
                            }
                        }
                    });
                }
            }

            // ==========================
            // 3) Ranking de PERIÓDICOS (tabla + gráfico)
            // ==========================
            const np = data.newspapers || { labels: [], data: [] };
            const npLabels = np.labels || [];
            const npData = np.data || [];

            // 3.1 Tabla
            const tableBody = document.querySelector('#newspaper-table tbody');
            if (tableBody) {
                tableBody.innerHTML = '';
                npLabels.forEach((name, idx) => {
                    const count = npData[idx] || 0;
                    const tr = document.createElement('tr');
                    tr.innerHTML = `
                        <td>${idx + 1}</td>
                        <td>${name}</td>
                        <td class="text-end">${count}</td>
                    `;
                    tableBody.appendChild(tr);
                });
            }

            // 3.2 Gráfico de barras
            const ctxNp = document.getElementById('newspapersChart');
            if (ctxNp) {
                if (chartInstances.newspapers) {
                    chartInstances.newspapers.destroy();
                }

                if (npLabels.length > 0) {
                    chartInstances.newspapers = new Chart(ctxNp, {
                        type: 'bar',
                        data: {
                            labels: npLabels,
                            datasets: [{
                                label: 'Noticias por periódico',
                                data: npData
                            }]
                        },
                        options: {
                            responsive: true,
                            maintainAspectRatio: false,
                            scales: {
                                y: { beginAtZero: true }
                            }
                        }
                    });
                }
            }

            // ==========================
            // 4) Rellenar <select id="filter-source"> con periódicos
            // ==========================
            const sel = document.getElementById('filter-source');
            if (sel) {
                const current = sel.value;  // por si ya había elegido uno

                sel.innerHTML = '<option value="">Todos</option>';
                npLabels.forEach(name => {
                    const opt = document.createElement('option');
                    opt.value = name;       // ej: "rpp.pe"
                    opt.textContent = name; // lo mismo que la tabla
                    sel.appendChild(opt);
                });

                // Restaurar selección si todavía existe
                if (current && npLabels.includes(current)) {
                    sel.value = current;
                }
            }
        })
        .catch(err => {
            console.error('Error cargando /api/stats', err);
        });
}


    function loadAICharts() { /* Lógica de ChartJS se mantiene igual que antes */ }

    // --- CONECTAR FORMULARIOS ---
    if (loginForm) {
        loginForm.addEventListener('submit', (e) => handleAuth(e, 'login'));
    }

    if (registerForm) {
        registerForm.addEventListener('submit', (e) => handleAuth(e, 'register'));
    }


        // Al terminar de definir todo:
    if (logoutButton) {
        logoutButton.addEventListener('click', async () => {
            await fetch('/logout');
            localStorage.removeItem('userPlan');
            await checkSession(); 
        });
    }


    const accountLink = document.getElementById('account-link');
        if (accountLink) {
        accountLink.addEventListener('click', (e) => {
        e.preventDefault();
        setActiveView(accountPlansArea);
    });
}

    checkSession();



    
});