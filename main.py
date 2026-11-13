"""
SLIP: Scriptable Layered Image Processor
Root Launcher Script
"""

from slip.app import main

if __name__ == "__main__":
    from slip.core.debug_log import debug_log
    import slip.layers.heightmap_layer as _hm
    debug_log(f"SLIP start; heightmap module loaded from: {_hm.__file__}")
    main()
