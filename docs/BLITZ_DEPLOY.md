# Deploy to blitz.cloud

This repository includes a root `Dockerfile` and reads the `PORT` environment variable, which matches the documented blitz.cloud GitHub deployment flow.

1. Create a GitHub repository and upload the contents of this package.
2. In `beta.blitz.cloud`, choose **Host something new** → **My own code**.
3. Connect GitHub or paste the public repository URL.
4. Select the branch.
5. Deploy. blitz.cloud should build the root `Dockerfile`.
6. In the app's **Environment** tab set `VIDA_API_TOKEN` and any provider credentials.
7. Restart after changing environment variables.
8. Verify `/health`, `/capabilities`, then `/docs`.

Recommended initial deployment has **no Google Solar key**. Earth Engine may also remain unconfigured until a valid Google Cloud/Earth Engine identity is ready.
