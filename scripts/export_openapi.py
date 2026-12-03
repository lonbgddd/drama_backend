"""python -m scripts.export_openapi  ->  docs/openapi.json, docs/openapi.yaml, docs/swagger.html"""
import json
import pathlib

import yaml

from app.main import app

out = pathlib.Path("docs")
out.mkdir(exist_ok=True)
spec = app.openapi()
(out / "openapi.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
(out / "openapi.yaml").write_text(yaml.safe_dump(spec, allow_unicode=True, sort_keys=False, width=100), encoding="utf-8")
(out / "swagger.html").write_text("""<!doctype html>
<html><head><meta charset="utf-8"><title>Short Drama API</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.17.14/swagger-ui.min.css"></head>
<body><div id="ui"></div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.17.14/swagger-ui-bundle.min.js"></script>
<script>SwaggerUIBundle({url:'openapi.json',dom_id:'#ui',persistAuthorization:true,tryItOutEnabled:true});</script>
</body></html>
""", encoding="utf-8")
print("wrote", [p.name for p in out.iterdir()])
