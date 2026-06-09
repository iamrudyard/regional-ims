"""Runtime configuration for the IMS desktop app.

XAMPP's default MySQL account is root with an empty password. Edit this file
directly if your local XAMPP instance uses different credentials.
"""

DB_HOST = "127.0.0.1"
DB_PORT = 3306
DB_USER = "root"
DB_PASSWORD = ""
DB_NAME = "ims_db"

# Bootstrap administrator, created on first launch if missing.
BOOTSTRAP_ADMIN_ON_START = True
BOOTSTRAP_ADMIN_FULL_NAME = "System Administrator"
BOOTSTRAP_ADMIN_USERNAME = "admin"
BOOTSTRAP_ADMIN_PASSWORD = "Rictu@dilg10"
BOOTSTRAP_ADMIN_ROLE = "Admin"
