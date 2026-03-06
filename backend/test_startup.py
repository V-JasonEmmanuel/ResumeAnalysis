import sys
print("Starting import test...")
try:
    import flask
    print("Flask imported")
    import neo4j
    print("Neo4j imported")
    import langchain
    print("Langchain imported")
    import torch
    print("Torch imported")
    from skill_validator import get_validator
    print("Validator imported")
    print("All imports successful")
except Exception as e:
    print(f"Import failed: {e}")
    import traceback
    traceback.print_exc()
