"""
SLIP: Scriptable Layered Image Processor
Root Launcher Script
"""

import sys

if __name__ == "__main__":
    if "--probe-gl" in sys.argv:  # slip.gl_probe, run by the frozen exe on itself
        from slip.gl_probe import main as probe_gl

        sys.exit(probe_gl())
    from slip.app import main

    main()
