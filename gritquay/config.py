import os

BAYS = {'ridge': '薄脊', 'shingle': '砾滩'}
SITES = ('north', 'south')
SITE_LABELS = {'north': '北站', 'south': '南站'}
MAX_PARTS = 64
MAX_PART_BYTES = 65_536
QUEUE_GROUP = 'gritquay-receiver'


def other(site):
    return SITES[1 - SITES.index(site)]


def dsn(site):
    return os.environ[f'GRIT_{site.upper()}']


def control_path():
    return os.environ.get('GRIT_CONTROL', '/control/gritquay.sqlite')
