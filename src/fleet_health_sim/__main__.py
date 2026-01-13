# =============================================================================
# Fleet Health Simulator - CLI Entrypoint
# =============================================================================
# This module enables running the simulator as a package:
#   python -m fleet_health_sim run --config config.yaml
#
# WHY __main__.py?
# Python looks for this file when you run a package with -m flag.
# It's the standard way to make a package executable.
# =============================================================================

from fleet_health_sim.cli import main

if __name__ == "__main__":
    main()
