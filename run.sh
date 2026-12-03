#!/bin/zsh
# stdio entry point: ssh macmini /path/to/shop-mcp/run.sh
export PATH=/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH  # uv: Homebrew on Apple Silicon or Intel, or its own installer
exec uv run --quiet --script "${0:A:h}/server.py"   # the clone may live anywhere, so resolve next to this script
