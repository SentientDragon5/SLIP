"""
SLIP GL probe: run in a child process at startup (`python -m slip.gl_probe`, or
`slip.exe --probe-gl` when frozen). Creates a hardware OpenGL 3.3 context and
prints its renderer name; exits non-zero when it cannot. Running it apart keeps
the app's own process free to load Mesa instead, and a crashing driver from
killing the app.
"""

import sys


def main() -> int:
    import moderngl

    try:
        context = moderngl.create_context(standalone=True, require=330)
    except Exception as e:
        if sys.stderr is not None:
            print(f"no OpenGL 3.3: {e}", file=sys.stderr)
        return 1
    if sys.stdout is not None:  # a frozen windowed exe may have no stdout: the exit code is the answer
        print(context.info["GL_RENDERER"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
