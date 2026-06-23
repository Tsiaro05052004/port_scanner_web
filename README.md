# 🛰️ Scanner de Ports TCP — Interface Web

Une application web pour scanner les ports TCP ouverts d'un hôte, avec
**progression en temps réel**, **détection de bannières de service** et
**export des résultats en CSV / PDF**.

Backend en **Python (Flask)**, interface en **HTML / CSS / JavaScript**.

## 📁 Structure du projet

```
port_scanner_web/
├── app.py                 # Serveur Flask : scan, streaming SSE, exports
├── requirements.txt       # Dépendances Python (Flask, reportlab)
├── templates/
│   └── index.html         # Page web
└── static/
    ├── style.css          # Styles (thème sombre, barre de progression)
    └── script.js          # Logique navigateur (EventSource, exports)
```

## 🚀 Installation et lancement

1. (Recommandé) Créez un environnement virtuel :
   ```bash
   python -m venv venv
   source venv/bin/activate      # Linux / macOS
   venv\Scripts\activate         # Windows
   ```

2. Installez les dépendances :
   ```bash
   pip install -r requirements.txt
   ```

3. Lancez le serveur :
   ```bash
   python app.py
   ```

4. Ouvrez votre navigateur sur :
   ```
   http://127.0.0.1:5000
   ```

## ✨ Fonctionnalités

- **Scan multithreadé rapide** (ThreadPoolExecutor).
- **Barre de progression en temps réel** via Server-Sent Events (SSE) :
  chaque port ouvert s'affiche dès qu'il est détecté, sans attendre la fin.
- **Détection de bannières** : récupère la bannière des services
  (SSH, FTP, SMTP, POP3, IMAP...) et envoie une requête HTTP `HEAD` sur les
  ports web pour identifier la version exacte du logiciel.
- **Export CSV** (compatible Excel) et **PDF** (rapport mis en forme).
- Résolution DNS (accepte IP ou nom de domaine).
- Bouton « Arrêter » pour interrompre un scan en cours.

## 🔧 Détails techniques

| Route | Méthode | Rôle |
|-------|---------|------|
| `/` | GET | Sert la page web. |
| `/scan` | GET (SSE) | Diffuse en continu : `start`, `progress`, `open`, `done`. |
| `/export/csv` | POST | Génère un fichier CSV à partir des résultats. |
| `/export/pdf` | POST | Génère un rapport PDF (reportlab). |

## ⚠️ Avertissement légal

N'utilisez cet outil **que** sur des systèmes que vous possédez ou que vous êtes
explicitement autorisé à tester.
