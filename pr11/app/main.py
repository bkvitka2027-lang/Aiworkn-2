import uuid
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from app.telemetry import setup_logging, request_id_var
from app.gateway import generate_draft, budget
from app.budget import BudgetExceeded

setup_logging()
app = FastAPI(title="Сузір'я — PR11")

class DraftIn(BaseModel):
    client_id: str
    facts: list[str]
    query: str
    fresh: bool = False

@app.middleware("http")
async def request_id_mw(request: Request, call_next):
    rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    token = request_id_var.set(rid)
    try:
        response = await call_next(request)
    finally:
        request_id_var.reset(token)
    response.headers["X-Request-ID"] = rid
    return response


# --- СПІЛЬНИЙ ШАБЛОН ДИЗАЙНУ ---
BASE_STYLE = """
<style>
  body { font-family: 'Segoe UI', system-ui, sans-serif; max-width: 800px; margin: 0 auto; padding: 2rem 1rem; color: #333; background: #fafafa; }
  nav { display: flex; gap: 10px; margin-bottom: 2rem; border-bottom: 2px solid #e5e7eb; padding-bottom: 10px; }
  nav a { text-decoration: none; color: #4b5563; padding: 8px 16px; border-radius: 6px; font-weight: 500; transition: 0.2s; }
  nav a:hover { background: #e5e7eb; color: #111827; }
  nav a.active { background: #2563eb; color: white; }
  label { display: block; margin-top: 1.2rem; font-weight: 600; font-size: 0.9rem; color: #374151; }
  input[type="text"], textarea { width: 100%; padding: 10px 12px; font: inherit; box-sizing: border-box; border: 1px solid #d1d5db; border-radius: 6px; outline: none; transition: border-color 0.2s, box-shadow 0.2s; background: #fff; }
  input[type="text"]:focus, textarea:focus { border-color: #3b82f6; box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.2); }
  textarea { min-height: 90px; resize: vertical; }
  .checkbox-row { display: flex; align-items: center; gap: 8px; margin-top: 1.2rem; font-weight: 600; font-size: 0.9rem; color: #374151; }
  button { margin-top: 1.5rem; background: #2563eb; color: #fff; border: 0; border-radius: 6px; padding: 12px 24px; font: inherit; font-weight: 600; cursor: pointer; transition: background 0.2s; width: 100%; }
  button:hover { background: #1d4ed8; }
  pre { background: #1f2937; color: #f3f4f6; padding: 1.2rem; border-radius: 8px; overflow-x: auto; font-family: Consolas, monospace; font-size: 0.9rem; line-height: 1.5; }
  h2 { margin-top: 2rem; font-size: 1.2rem; color: #111827; }
  .card { background: #fff; padding: 1.5rem; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); border: 1px solid #e5e7eb; }
</style>
"""

def render_page(title: str, active_tab: str, content: str):
    tabs = [
        ("/", "Чернетка"),
        ("/budget-page", "Бюджет"),
        ("/docs", "API Docs")
    ]
    nav_html = "".join(
        f'<a href="{href}" class="{"active" if href == active_tab else ""}">{name}</a>'
        for href, name in tabs
    )
    return f"""
    <!doctype html>
    <html lang="uk">
    <head><meta charset="utf-8"><title>Сузір'я — {title}</title>{BASE_STYLE}</head>
    <body>
      <h1>Помічник оператора «Сузір'я»</h1>
      <nav>{nav_html}</nav>
      {content}
    </body>
    </html>
    """


# --- ГОЛОВНА СТОРІНКА (ЧЕРНЕТКА) ---
@app.get("/", response_class=HTMLResponse)
async def index():
    content = f"""
    <p style="color: #6b7280; margin-bottom: 1.5rem;">Створення чернетки відповіді клієнту з журналом, кешем і денним лімітом витрат.</p>
    <div class="card">
      <form id="f">
        <label>Client ID</label>
        <input type="text" name="client_id" value="c1" required>
        
        <label>Факти звернення (по одному на рядок)</label>
        <textarea name="facts">order 123
paid</textarea>
        
        <label>Запит клієнта</label>
        <textarea name="query" required>Коли доставка?</textarea>
        
        <div class="checkbox-row">
          <input type="checkbox" name="fresh" id="fresh">
          <label for="fresh" style="margin: 0; cursor: pointer;">Обійти кеш (fresh)</label>
        </div>
        
        <button type="submit">Створити чернетку</button>
      </form>
    </div>

    <h2>Результат</h2>
    <pre id="out">Очікування запиту...</pre>

    <script>
      document.getElementById('f').addEventListener('submit', async (e) => {{
        e.preventDefault();
        const out = document.getElementById('out');
        out.textContent = 'Завантаження...';
        
        const fd = new FormData(e.target);
        const body = {{
          client_id: fd.get('client_id'),
          facts: fd.get('facts').split('\\n').map(s => s.trim()).filter(Boolean),
          query: fd.get('query'),
          fresh: fd.get('fresh') === 'on'
        }};
        
        try {{
          const r = await fetch('/api/drafts', {{
            method: 'POST',
            headers: {{'Content-Type': 'application/json'}},
            body: JSON.stringify(body)
          }});
          const j = await r.json();
          out.textContent = 'HTTP ' + r.status + '\\n\\n' + JSON.stringify(j, null, 2);
        }} catch (err) {{
          out.textContent = 'Помилка мережі: ' + err.message;
        }}
      }});
    </script>
    """
    return render_page("Чернетка", "/", content)


# --- СТОРІНКА БЮДЖЕТУ ---
@app.get("/budget-page", response_class=HTMLResponse)
async def budget_page():
    try:
        s = budget.check()
        status_color = "#dc2626" if s['warn'] else "#16a34a"
        warn_text = "<p style='color:#dc2626; font-weight:bold;'>⚠️ Увага: витрачено понад 80% ліміту!</p>" if s['warn'] else ""
        
        content = f"""
        <p style="color: #6b7280; margin-bottom: 1.5rem;">Поточний стан денного ліміту витрат. Оновлюється при кожному запиті.</p>
        <div class="card">
          <h2 style="margin-top: 0;">Денний бюджет</h2>
          {warn_text}
          <div style="display: flex; justify-content: space-between; padding: 10px 0; border-bottom: 1px solid #eee;">
            <strong>Ліміт:</strong> <span>${s['limit']:.5f}</span>
          </div>
          <div style="display: flex; justify-content: space-between; padding: 10px 0; border-bottom: 1px solid #eee;">
            <strong>Витрачено:</strong> <span style="color: {status_color}; font-weight: bold;">${s['spent']:.5f}</span>
          </div>
          <div style="display: flex; justify-content: space-between; padding: 10px 0;">
            <strong>Залишок:</strong> <span>${s['remaining']:.5f}</span>
          </div>
          
          <button onclick="location.reload()" style="margin-top: 1rem; background: #4b5563;">Оновити дані</button>
        </div>
        """
    except Exception as e:
        content = f"<div class='card'><h2 style='color:red'>Помилка</h2><pre>{e}</pre></div>"
    
    return render_page("Бюджет", "/budget-page", content)


# --- API ЕНДПОІНТИ ---
@app.post("/api/drafts")
async def create_draft(body: DraftIn):
    draft_id = uuid.uuid4().hex[:8]
    rid = request_id_var.get()
    try:
        result = generate_draft(
            draft_id=draft_id,
            client_id=body.client_id,
            facts=body.facts,
            client_query=body.query,
            fresh=body.fresh,
        )
        return {"ok": True, "request_id": rid, **result}
    except BudgetExceeded as e:
        return JSONResponse(
            status_code=429,
            headers={"Retry-After": "86400", "X-Request-ID": rid},
            content={
                "ok": False, "error": "budget", "kind": "budget",
                "message": f"Денний ліміт вичерпано ({e.spent:.5f}/{e.limit:.5f} USD). Відновиться о {e.reset_at}.",
                "request_id": rid, "reset_at": e.reset_at,
            },
        )
    except Exception as ex:
        return JSONResponse(
            status_code=500,
            content={"ok": False, "error": "internal", "kind": "all_attempts_failed", "request_id": rid, "message": str(ex)},
        )

@app.get("/api/budget")
async def budget_state():
    s = budget.check()
    return {"request_id": request_id_var.get(), **s}