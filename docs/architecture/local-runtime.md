# Local Web Runtime and Tauri Desktop

## Current implementation status (2026-12-11)

The initial Web/Tauri implementation now exists and is built in CI:
- React uses a shared runtime adapter; browser mode is same-origin and desktop mode receives a Tauri-injected sidecar URL and ephemeral token.
- The Tauri 2 shell starts a loopback-only Python sidecar on a dynamic port and consumes its JSON readiness handshake.
- CI builds the PyInstaller onedir sidecar, smoke-tests startup/authentication, formats/checks Rust and builds the Linux desktop executable.

Not yet verified: launching the native WebView, producing/installing a .deb or AppImage, GDAL/PROJ runtime completeness in a packaged desktop launch, native folder selection, child crash/no-orphan behavior, and secure local-browser production bootstrap. The Playwright UI tests currently mock the gateway.
## 1. Objective

Ship two supported ways to run GeoMindLite without maintaining two applications:

1. **React Local Web:** a browser opens a local GeoMindLite URL.
2. **Tauri Desktop:** a native desktop shell opens the exact same React application and manages the local Python backend.

Both modes use the same FastAPI routes, workspace format, job system, agent, geospatial services and frontend components.

## 2. Runtime topology

### Development

    Browser
      | http://127.0.0.1:5174
      v
    Vite dev server -- /api proxy --> FastAPI :8000
                                          |
                                          +-- workspace on local disk
                                          +-- SQLite
                                          +-- raster/vector data

### Installed browser application

    Browser -- http://127.0.0.1:<chosen-port> --> FastAPI
                                                    |-- /api/v1/*
                                                    |-- /assets/*
                                                    +-- index.html (React build)

The local gateway serves the React production build from an application-assets directory. API routes take precedence over the SPA fallback. Unknown API routes must return a JSON 404, never the React index document.

### Tauri desktop

    Tauri 2 (Rust)
       |-- loads bundled React build in WebView
       |-- opens native file/folder dialogs
       |-- starts Python sidecar with isolated runtime config
       |-- waits for ready handshake (port + session token)
       |-- stops sidecar on exit
       v
    FastAPI sidecar on 127.0.0.1:<ephemeral-port>
       |-- shared API and application services
       +-- user-selected workspace

## 3. Shared frontend contract

The React application must not branch into separate desktop and browser implementations for ordinary features. Introduce a small runtime adapter with capabilities such as:
- runtime.mode: web or desktop.
- runtime.selectWorkspace(): browser path entry/permission flow versus native folder picker.
- runtime.openExternal(url): browser-safe external link versus Tauri shell plugin with URL allowlist.
- runtime.getApiBaseUrl(): same-origin in browser production; loopback sidecar URL in Tauri.
- runtime.getSessionToken(): ephemeral token provided by the shell bootstrap.
- runtime.getVersion(): frontend/backend compatibility display.

The default web adapter must work without Tauri globals. The desktop adapter must fail closed if the bridge is absent or the sidecar handshake is invalid. Avoid direct Tauri globals scattered through components.

## 4. Backend process lifecycle

The backend sidecar must:
1. Receive an explicit workspace root only after user selection or existing trusted configuration.
2. Bind to loopback only.
3. Acquire an available port without a check-then-bind race. Prefer the backend to bind port 0 itself and report the bound port through a dedicated machine-readable startup channel.
4. Generate or receive a cryptographically random session token for this launch.
5. Expose a readiness endpoint that verifies startup completion and API compatibility.
6. Log to a rotating local file or bounded sidecar log stream; do not mix structured handshake messages with ordinary logs.
7. Handle SIGTERM/normal shutdown and close the database, event bus and job registry.
8. Be terminated by Tauri if startup times out, the WebView exits or shutdown is requested.
9. Avoid orphan processes. The Rust shell records the child process handle and owns its lifecycle.

A fixed port is not the default: it creates collisions between multiple sessions and unrelated local services.

## 5. Authentication and browser-origin safety

The gateway must not trust that loopback implies a trusted caller. A local web page can attempt requests to loopback services.

Production local mode therefore requires:
- A random token generated per launch.
- Token delivery only to the trusted React runtime (for Tauri, through a controlled bootstrap/IPC channel; for local browser, through a same-origin bootstrap endpoint protected by a one-time nonce or equivalent mechanism).
- Authorization on all non-health API routes.
- Strict host and origin validation, including DNS-rebinding protections.
- No permissive wildcard CORS in production.
- No token in URL query parameters, logs, browser history or persistent localStorage.
- A clear distinction between development CORS and production policy.

The existing optional bearer-token behavior is not by itself a complete production desktop security model. Harden it before publishing an installer.

## 6. Static asset serving

The gateway may serve the React production build:
- Mount static assets from an application-owned directory, not from the workspace.
- Resolve asset paths beneath the configured static root; reject traversal.
- Use immutable caching for hashed assets and no-cache for the HTML entrypoint.
- Use SPA fallback only for browser routes, not API routes or tile endpoints.
- Provide a clean error if frontend assets are missing.
- Keep Vite development proxy behavior unchanged.

Tauri may either load the bundled frontend through its asset protocol or through a loopback URL. The chosen approach must be tested with MapLibre workers, style assets, WebAssembly if introduced, and CSP. Do not assume a dev URL will work in a packaged app.

## 7. Workspace selection and filesystem permissions

- The workspace is a user-owned folder containing SQLite, objects, scenes, derived outputs, cache and skill definitions.
- Browser mode cannot silently access arbitrary local paths. It must use an explicit path entered by the user and let the backend validate it, or use a browser-supported file import flow.
- Desktop mode uses a native folder picker. The selected path is passed through a narrow Tauri command and validated by Python.
- Tauri capability configuration grants only required dialogs and shell lifecycle functions.
- Do not grant arbitrary filesystem or shell permissions to the WebView.
- Workspace changes require a clean close/reopen sequence; the current single-workspace-per-process invariant remains unless a separate migration explicitly changes it.

## 8. Packaging strategy

### First supported package

Use a directory-based (onedir) Python sidecar:
- Bundle the Python runtime and geospatial dependencies.
- Keep GDAL/PROJ data files and shared libraries discoverable.
- Include license notices and dependency inventory.
- Use a deterministic build environment and record build metadata.
- Bundle Tauri frontend assets and sidecar binaries per target triple.
- Provide an installer/archive with a predictable workspace location and logs.

### Deferred

- PyInstaller one-file mode.
- Auto-updates.
- Code signing/notarization until release targets are chosen.
- Installer-driven Python environment creation.
- Cloud sync and remote workspace mounting.

### Supported-platform matrix

The project must declare supported OS/architecture pairs before release. Verify Linux x86_64 first; macOS and Windows require their own sidecar builds and smoke tests. Cross-compiling the Python geospatial runtime should not be assumed to work.

## 9. Development commands

Keep existing uv and bun workflows. Add commands only after the actual scripts exist.

Backend:
    uv run uvicorn geomindlite.server.app:app --host 127.0.0.1 --port 8000

React local development:
    cd web && bun run dev

React checks:
    cd web && bun run check && bun test && bun run build

Tauri development target (not yet implemented):
    cd src-tauri && bunx tauri dev

The exact Tauri command and packaging scripts must be verified when the scaffold is added. Do not document a command as operational until it has been run successfully.

## 10. Acceptance criteria

- The same React build runs in browser and Tauri.
- Both runtimes call the same versioned API.
- Tauri starts, detects readiness and stops the backend without orphaning it.
- A failed backend startup produces an actionable UI error.
- Two local app instances do not collide on a fixed port.
- Unauthorized cross-origin requests cannot use the API.
- Workspace files remain outside the application bundle.
- Packaged app can read GDAL/PROJ resources and render real GeoTIFF tiles.
- A browser local web app launches without installing Tauri.
