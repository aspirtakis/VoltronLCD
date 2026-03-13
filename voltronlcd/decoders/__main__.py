"""Allow running decoders standalone for testing.

Usage:
    python -m voltronlcd.decoders votol
    python -m voltronlcd.decoders fardriver
"""
import sys

if len(sys.argv) < 2:
    print("Usage: python -m voltronlcd.decoders [votol|fardriver]")
    sys.exit(1)

decoder = sys.argv[1].lower()
if decoder == "votol":
    from voltronlcd.decoders import votol
    votol  # module runs its __main__ block via import
elif decoder == "fardriver":
    from voltronlcd.decoders import fardriver
    fardriver
else:
    print(f"Unknown decoder: {decoder}")
    sys.exit(1)
