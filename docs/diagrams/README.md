# Diagrams

| Diagram | PNG | Editable |
|---|---|---|
| Requirements whiteboard | [01-requirements-whiteboard.png](01-requirements-whiteboard.png) | [.excalidraw](01-requirements-whiteboard.excalidraw) |
| Architecture on AWS | [02-architecture-aws.png](02-architecture-aws.png) | [.excalidraw](02-architecture-aws.excalidraw) |
| Architecture on Azure | [03-architecture-azure.png](03-architecture-azure.png) | [.excalidraw](03-architecture-azure.excalidraw) |
| Release flow | [04-release-flow.png](04-release-flow.png) | [.excalidraw](04-release-flow.excalidraw) |

**Edit by hand:** open a `.excalidraw` file on [excalidraw.com](https://excalidraw.com) (menu > Open), change it, export PNG.

**Edit as code:** the diagrams are generated from [`tools/diagrams.mjs`](tools/diagrams.mjs), so they stay consistent and reviewable in pull requests.

```bash
cd docs/diagrams/tools
npm install
node build.mjs     # writes .excalidraw and .svg
node render.mjs    # writes .png (needs Playwright with Chromium)
```
