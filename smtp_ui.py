"""smtp_ui.py — SMTP Settings modal dialog and callbacks.

Mirrors results_ui.py + results_callbacks.py:
    build_smtp_dialog()  -> dict of component handles
    open_smtp_dialog()   -> prefill from saved config
    save_smtp_click()    -> persist to ./data/smtp_config.json
    cancel_smtp_dialog() -> hide
    test_connection_click() -> opens & logs in to verify
"""
from __future__ import annotations

import logging
import smtplib
import ssl

import gradio as gr

from email_sender import smtp_configured
from smtp_settings import load_config, mask_password, save_config

logger = logging.getLogger(__name__)


def build_smtp_dialog():
    """Return dict of handles for wiring in app.py."""
    with gr.Column(visible=False, elem_classes=["modal-overlay", "smtp-modal"]) as dialog:
        with gr.Column(elem_classes=["modal-box", "smtp-modal-box"]):
            gr.Markdown(
                "### ⚙️ SMTP Settings\n"
                "Credentials are stored locally in `./data/smtp_config.json` "
                "(file permissions `0600` on POSIX)."
            )

            with gr.Row():
                host = gr.Textbox(
                    label="SMTP host", placeholder="smtp.gmail.com", lines=1,
                )
                port = gr.Number(
                    label="Port", value=587, precision=0, minimum=1, maximum=65535,
                )

            with gr.Row():
                user = gr.Textbox(
                    label="Username / From address",
                    placeholder="you@gmail.com", lines=1,
                )
                password = gr.Textbox(
                    label="Password / App password",
                    type="password", lines=1,
                )

            with gr.Row():
                from_name = gr.Textbox(
                    label="From display name (optional)",
                    placeholder="Acme Recruiting", lines=1,
                )

            with gr.Row():
                use_tls = gr.Checkbox(
                    label="Use STARTTLS (port 587)",
                    value=True,
                )
                use_ssl = gr.Checkbox(
                    label="Use implicit SSL (port 465)",
                    value=False,
                )

            gr.Markdown(
                "**Gmail users:** create an "
                "[App Password](https://support.google.com/accounts/answer/185833) — "
                "your normal login password will **not** work."
            )

            with gr.Row():
                save_btn = gr.Button("💾 Save", variant="primary", scale=2)
                test_btn = gr.Button("🔌 Test connection", variant="secondary", scale=2)
                cancel_btn = gr.Button("Cancel", variant="stop", scale=1)

            status_md = gr.Markdown("")

    return {
        "dialog": dialog,
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "from_name": from_name,
        "use_tls": use_tls,
        "use_ssl": use_ssl,
        "save_btn": save_btn,
        "test_btn": test_btn,
        "cancel_btn": cancel_btn,
        "status_md": status_md,
    }


# --------------------------------------------------------------------------- #
# Callbacks
# --------------------------------------------------------------------------- #
def _status_line() -> str:
    cfg = load_config()
    if smtp_configured() and cfg.get("password"):
        return (
            f"✅ **Configured** — "
            f"{cfg.get('user','?')} via {cfg.get('host','?')}:{cfg.get('port','?')} "
            f"(password {mask_password(cfg.get('password',''))})"
        )
    return "⚠️ **Not configured** — fill in the fields above and click Save."


def open_smtp_dialog():
    """Outputs: dialog, host, port, user, password, from_name, use_tls, use_ssl, status."""
    cfg = load_config()
    return (
        gr.update(visible=True),
        gr.update(value=cfg.get("host", "")),
        gr.update(value=int(cfg.get("port", 587) or 587)),
        gr.update(value=cfg.get("user", "")),
        gr.update(value=cfg.get("password", "")),
        gr.update(value=cfg.get("from_name", "")),
        gr.update(value=bool(cfg.get("use_tls", True))),
        gr.update(value=bool(cfg.get("use_ssl", False))),
        _status_line(),
    )


def cancel_smtp_dialog():
    return gr.update(visible=False), ""


def save_smtp_click(host, port, user, password, from_name, use_tls, use_ssl):
    """Outputs: status_md."""
    if use_tls and use_ssl:
        return "⚠️ Choose **either** STARTTLS **or** implicit SSL, not both."
    if not str(host).strip() or not str(user).strip():
        return "⚠️ Host and username are required."
    if not str(password):
        return "⚠️ Password is required."

    result = save_config({
        "host": host, "port": int(port or 587),
        "user": user, "password": password,
        "from_name": from_name or "",
        "use_tls": bool(use_tls), "use_ssl": bool(use_ssl),
    })
    if result["ok"]:
        return f"✅ {result['message']} — {_status_line()}"
    return f"❌ {result['message']}"


def test_connection_click(host, port, user, password, from_name, use_tls, use_ssl):
    """Outputs: status_md. Does not save — just tries to connect + login."""
    if not str(host).strip() or not str(user).strip() or not str(password):
        return "⚠️ Fill in host, username, and password first."
    if use_tls and use_ssl:
        return "⚠️ Choose **either** STARTTLS **or** implicit SSL, not both."

    try:
        port_i = int(port or 587)
        context = ssl.create_default_context()
        if use_ssl:
            server = smtplib.SMTP_SSL(host, port_i, context=context, timeout=15)
        else:
            server = smtplib.SMTP(host, port_i, timeout=15)
            if use_tls:
                server.starttls(context=context)
        server.login(user, password)
        try:
            server.quit()
        except Exception:
            pass
        return f"✅ Connected and logged in successfully via {host}:{port_i}."
    except Exception as e:
        logger.warning(f"SMTP test failed: {e}")
        return f"❌ Connection failed: {e}"