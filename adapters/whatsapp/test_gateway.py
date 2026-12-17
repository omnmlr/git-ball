import argparse
import json
import sys

p = argparse.ArgumentParser()
p.add_argument('--config', required=True)
a = p.parse_args()
print(a.config + '|' + json.load(sys.stdin)['text'])
