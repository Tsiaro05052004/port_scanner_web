#!/usr/bin/env python3

import socket
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import json
import io
import csv
from datetime import datetime
from flask import Flask, render_template, request, jsonify, Response, send_file

app = Flask(__name__)

# Ports sur lesquels on tente une requête HTTP si aucune bannière n'est reçue
HTTP_PROBE_PORTS = {80, 81, 591, 8000, 8008, 8080, 8081, 8888, 443, 8443}


def scan_and_grab(target_ip, port, timeout=1.0, grab=True):
    """
    Teste un port TCP. S'il est ouvert, identifie le service et tente de
    récupérer une bannière. Retourne un dict ou None.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            # connect_ex renvoie 0 si la connexion réussit
            if s.connect_ex((target_ip, port)) != 0:
                return None

            try:
                service = socket.getservbyport(port, "tcp")
            except OSError:
                service = "Inconnu"

            banner = ""
            if grab:
                # 1) Beaucoup de services envoient une bannière dès la connexion
                #    (SSH, FTP, SMTP, POP3, IMAP...)
                try:
                    s.settimeout(min(timeout, 1.5))
                    banner = s.recv(1024).decode("utf-8", errors="ignore")
                except Exception:
                    banner = ""

                # 2) Sinon, pour un port HTTP probable, on envoie une requête HEAD
                if not banner.strip() and port in HTTP_PROBE_PORTS:
                    try:
                        req = f"HEAD / HTTP/1.0\r\nHost: {target_ip}\r\n\r\n"
                        s.sendall(req.encode())
                        banner = s.recv(1024).decode("utf-8", errors="ignore")
                    except Exception:
                        pass

                # Nettoyage : on condense les espaces / sauts de ligne
                banner = " ".join(banner.split())
                if len(banner) > 160:
                    banner = banner[:160] + "…"

            return {"port": port, "service": service, "banner": banner}
    except Exception:
        return None


def sse(event, data):
    """Formate un message Server-Sent Event."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def parse_params(src):
    """Valide et normalise les paramètres de scan. Retourne (params, erreur)."""
    host = (src.get("host") or "").strip()
    if not host:
        return None, "Veuillez spécifier un hôte cible."
    try:
        port_start = int(src.get("port_start", 1))
        port_end = int(src.get("port_end", 1024))
        threads = int(src.get("threads", 100))
        timeout = float(src.get("timeout", 1.0))
    except (ValueError, TypeError):
        return None, "Paramètres numériques invalides."

    if not (1 <= port_start <= port_end <= 65535):
        return None, "Plage de ports invalide (1 - 65535)."

    grab = str(src.get("grab", "true")).lower() in ("1", "true", "yes", "on")

    return {
        "host": host,
        "port_start": port_start,
        "port_end": port_end,
        "threads": max(1, min(threads, 500)),
        "timeout": max(0.1, min(timeout, 5.0)),
        "grab": grab,
    }, None


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/scan")
def scan():
    """Scan en streaming : diffuse la progression et les ports ouverts (SSE)."""
    params, error = parse_params(request.args)
    if error:
        return jsonify({"error": error}), 400

    def generate():
        # Résolution DNS
        try:
            target_ip = socket.gethostbyname(params["host"])
        except socket.gaierror:
            yield sse("error", {"message": f"Impossible de résoudre '{params['host']}'."})
            return

        total = params["port_end"] - params["port_start"] + 1
        yield sse("start", {"host": params["host"], "ip": target_ip, "total": total})

        open_ports = []
        done = 0
        start_time = time.time()

        with ThreadPoolExecutor(max_workers=params["threads"]) as executor:
            futures = {
                executor.submit(scan_and_grab, target_ip, port,
                                params["timeout"], params["grab"]): port
                for port in range(params["port_start"], params["port_end"] + 1)
            }
            for future in as_completed(futures):
                done += 1
                res = future.result()
                if res:
                    open_ports.append(res)
                    yield sse("open", res)
                # On envoie la progression régulièrement (et au dernier port)
                if done % 5 == 0 or done == total:
                    yield sse("progress", {
                        "done": done,
                        "total": total,
                        "percent": round(done / total * 100, 1),
                    })

        open_ports.sort(key=lambda x: x["port"])
        duration = round(time.time() - start_time, 2)
        yield sse("done", {
            "host": params["host"],
            "ip": target_ip,
            "duration": duration,
            "total": total,
            "open_ports": open_ports,
        })

    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return Response(generate(), mimetype="text/event-stream", headers=headers)


@app.route("/export/csv", methods=["POST"])
def export_csv():
    data = request.get_json(silent=True) or {}
    rows = data.get("open_ports", [])

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Port", "Protocole", "Service", "Banniere"])
    for r in rows:
        writer.writerow([r.get("port"), "TCP", r.get("service", ""), r.get("banner", "")])

    # utf-8-sig pour qu'Excel ouvre correctement les accents
    mem = io.BytesIO(output.getvalue().encode("utf-8-sig"))
    fname = f"scan_{data.get('ip', 'resultats')}_{datetime.now():%Y%m%d_%H%M%S}.csv"
    return send_file(mem, mimetype="text/csv", as_attachment=True, download_name=fname)


@app.route("/export/pdf", methods=["POST"])
def export_pdf():
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.platypus import (SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer)
    from reportlab.lib.styles import getSampleStyleSheet

    data = request.get_json(silent=True) or {}
    rows = data.get("open_ports", [])
    host = data.get("host", "—")
    ip = data.get("ip", "—")
    duration = data.get("duration", "—")

    mem = io.BytesIO()
    doc = SimpleDocTemplate(mem, pagesize=A4, title="Rapport de scan de ports")
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("Rapport de scan de ports TCP", styles["Title"]))
    elements.append(Spacer(1, 0.3 * cm))
    info = (f"<b>Cible :</b> {host} ({ip})<br/>"
            f"<b>Date :</b> {datetime.now():%Y-%m-%d %H:%M:%S}<br/>"
            f"<b>Durée du scan :</b> {duration} s<br/>"
            f"<b>Ports ouverts :</b> {len(rows)}")
    elements.append(Paragraph(info, styles["Normal"]))
    elements.append(Spacer(1, 0.5 * cm))

    table_data = [["Port", "Proto", "Service", "Bannière"]]
    for r in rows:
        banner = (r.get("banner", "") or "")[:60]
        table_data.append([str(r.get("port", "")), "TCP", r.get("service", ""), banner])

    if len(table_data) == 1:
        table_data.append(["—", "—", "Aucun port ouvert", "—"])

    table = Table(table_data, colWidths=[2 * cm, 1.5 * cm, 3.5 * cm, 8 * cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0ea5e9")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(table)

    doc.build(elements)
    mem.seek(0)
    fname = f"scan_{ip}_{datetime.now():%Y%m%d_%H%M%S}.pdf"
    return send_file(mem, mimetype="application/pdf", as_attachment=True, download_name=fname)


if __name__ == "__main__":
    print("=" * 55)
    print("  Scanner de ports web démarré")
    print("  Ouvrez votre navigateur sur : http://127.0.0.1:5000")
    print("=" * 55)
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
