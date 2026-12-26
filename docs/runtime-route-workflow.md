# Runtime route-manager application integration

## Native WSPR on RP1

Ordinary native WSPR uses the selected GPIO4 or GPIO20 route. Leave the development confirmation argument absent for antenna operation. When transmission is enabled, the scheduler checks the active route and passive endpoint state and binds a single-use operation to each prepared WSPR frame. At execution the backend checks the provider, route generation, endpoint ownership, and cleanup state before enabling RF. The non-radiating declaration applies to explicit bench runs.

## Transient local development confirmation

The canonical managed launch can include one `--rp1-development-confirmation-json <json>` argument, with optional `--no-web`. The JSON must contain exactly `enabled`, `route`, `operation_id`, `physical_connection_confirmed`, `attenuation_and_load_confirmed`, `bounded_operation_confirmed`, `non_radiating_topology_confirmed`, and `experimental_status_acknowledged`. All boolean fields must be true, the route must be `GPIO4` or `GPIO20`, and the operation ID must contain 8–64 ASCII letters, digits, dots, underscores, or hyphens. The application also checks the selected route and current provider state before binding each finite request.

This transient launch argument is available to local WSPR, QRSS, FSKCW, and DFCW scheduling. It is excluded from INI and public configuration serialization. Keep local Enable off during restart, then enable only the intended bounded development batch and disable it when that batch ends. The confirmation does not impose a batch timeout or enable transmission by itself; it binds finite requests prepared during that process launch. It does not change Fleet target permissions or create confirmations on those targets.

## Route ownership

The [optional driver](rp1-gpclk-dkms-installation.md) owns overlay changes and the resident pair. WsprryPi requests the saved route at startup and uses the ordinary settings writer for changes. Frame preparation verifies the selected pin without installing a driver or repairing routes. A failed check denies output. A successful route request alone never authorizes transmission.
