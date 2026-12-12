# Deploy the public demo

The existing Render deployment tracks codex/public-demo. The integrated development branch does not update that deployment automatically. The public entry point is demo.py. Visitors can analyze three bundled samples,
inspect their incidents and export incident JSON. The image only packages demo
dependencies and source. It requires no model, database, secret or volume.

On Render, create a Blueprint from the repository branch that contains render.yaml.
The Blueprint selects Dockerfile.demo, a free web service and a health check.
After deployment, open the HTTPS URL Render assigns and analyze each sample.

To verify on any Docker host:

    docker build -f Dockerfile.demo -t astraeus-demo .
    docker run --rm -p 127.0.0.1:10000:10000 astraeus-demo

Open http://127.0.0.1:10000. The Linux CI workflow builds the same image, probes
the health endpoint and exercises all three samples. For another container host,
use Dockerfile.demo, set PORT as needed, and route HTTPS to that port.

Use app.py for the original local workflow, including private logs and local RCA.

Verified on 2026-11-17: Linux amd64 image built, health endpoint returned OK on an overridden PORT, and all three sample analysis flows passed inside the non-root container.
