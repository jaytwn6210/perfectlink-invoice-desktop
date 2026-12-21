"""Local trial launcher; no release or update installation workflow."""

import json
import sys

from desktop_app import main, resource_path


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        resources = ["desktop/index.html", "desktop/prep.html", "desktop/prep.js", "desktop/workflow.js", "desktop/company_header.png", "assets/app.ico"]
        print(json.dumps({name: resource_path(name).is_file() for name in resources}))
        raise SystemExit(0 if all(resource_path(name).is_file() for name in resources) else 1)
    main(trial=True)
