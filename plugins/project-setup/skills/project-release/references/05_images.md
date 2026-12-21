# Container images for other people to run

This page owns `release-image.yml`: publishing a part as an image on ghcr.io, for both amd64 and arm64. Add it with `bash <skill folder>/scripts/add.sh image <part>`, then fill `MANIFEST` (the file that holds the version), `IMAGE`, `CONTEXT`, `DOCKERFILE`, `DESCRIPTION` and `LICENSE`.

A project publishes an image only for other people to run, such as a tool image or a migration image. Its own deploy still builds from source on the server and pulls nothing (`project-setup/references/10_production.md` § The deploy), because a deploy that builds from the checkout cannot run an image that differs from its commit. `release-image.yml` is the shape the project-setup skill's own migration image uses (`project-setup/references/06_backend.md` § Migrations):

- Each platform builds on its own native runner (`ubuntu-24.04`, `ubuntu-24.04-arm`), because a compiled image built under emulation takes many times longer. The build jobs push untagged images by digest, and one job joins them under the version tag.
- `<version>` never moves. The moving tags in `MOVING`, such as `<major>.<minor>` and `latest`, follow the newest version. The merge job asks `plan.sh` again before it moves them, so a run whose version is lower than one already tagged, slow or re-run, leaves them where the newer run put them.
- A version already in the registry is never built again. A Dockerfile change ships only with a new version.
- A consumer pins `<image>:<version>@sha256:<digest>`. The digest is what runs; the tag says which version it is. A moving tag alone drifts between machines, because compose pulls only a missing image.
- The first publish creates the package on ghcr.io, and a new package can start private. Check its visibility once in the package's settings.

Docker Hub and other registries are not covered: the workflow signs in to ghcr.io with the job's own token.
