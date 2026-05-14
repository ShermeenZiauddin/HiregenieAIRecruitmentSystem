import os
import glob
from app import create_app

app = create_app()

if __name__ == "__main__":
    extra_files = (
        glob.glob("templates/**/*.html", recursive=True) +
        glob.glob("static/**/*.js",      recursive=True) +
        glob.glob("static/**/*.css",     recursive=True)
    )

    app.run(
        debug=True,
        use_reloader=True,
        reloader_type="stat",   # polling-based, more reliable on Windows
        extra_files=extra_files
    )