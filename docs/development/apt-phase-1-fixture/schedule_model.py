# SPDX-License-Identifier: MIT
"""Prepare a disposable Docker build copy only. Never patch a checkout."""
from pathlib import Path

if not (Path('/.dockerenv').exists() and Path.cwd() == Path('/tmp/app/src')
        and Path('/src/src').is_dir() and not Path.cwd().samefile('/src/src')):
    raise SystemExit('Requires disposable /tmp/app/src and a separate read-only /src')


def edit(name, old, new):
    path = Path(name)
    text = path.read_text()
    if text.count(old) != 1:
        raise ValueError(name)
    path.write_text(text.replace(old, new))


Path('tests/pi_managed_main_fixture.cpp').write_bytes(Path(__file__).with_name('schedule_main.cpp').read_bytes())
# The guest models RP1 identity only at the scheduler and readiness boundaries.
# The executable must still explicitly select the simulator.
p='application_control/advanced_runtime.cpp'
edit(p,'config.transmit_backend==TransmitBackendKind::RP1_GPCLK','config.simulated_backend_override && config.transmit_backend==TransmitBackendKind::SIMULATED')
edit(p,'{"backend",route.at("backend")}', '{"backend","rp1-gpclk"}')
p='scheduling_runtime.cpp'
edit(p,'config.transmit_backend != TransmitBackendKind::RP1_GPCLK ||\n            !acknowledge','config.transmit_backend != TransmitBackendKind::SIMULATED ||\n            !acknowledge')
edit(p,'            wsprrypi::poll_pi_managed_migration();','''            wsprrypi::poll_pi_managed_migration();
            if(config.simulated_backend_override && std::filesystem::exists("/fixture/seed")){
                std::ifstream input("/fixture/seed");
                nlohmann::json update;input>>update;
                std::filesystem::rename("/fixture/seed","/fixture/read-seed");
                patch_all_from_web(update);
                std::ofstream("/fixture/seeded")<<"ok";
            }''')
Path(p).write_text('#include <filesystem>\n#include <fstream>\n#include "config_handler.hpp"\n'+Path(p).read_text())
# The provider's runtime socket always asserts a physical RP1 output latch.
# A separate simulator has no RP1 authorization operation. Never apply that
# hardware-only callback to the simulator. The package hold still applies.
edit('rp1_gpclk_route_service.cpp',
     '         set_rp1_route_transaction_inhibited(inhibited);',
     '         if (!config.simulated_backend_override) set_rp1_route_transaction_inhibited(inhibited);')
