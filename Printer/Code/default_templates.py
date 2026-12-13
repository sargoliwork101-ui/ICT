"""تنظیم متن‌های پیش‌فرض جداگانه، بدون دست‌زدن به قالب‌های جاری."""
import config
import witness_store

PASS_DEFAULT = 'QR{{user-code}\n\n18\n\n{date,short}\n\n{time,short}\n\n{serial}}\n\nQC\n\nPASS'
KEYS = ('pass', 'fail', 'witness')
MAX_LENGTH = witness_store.TEMPLATE_MAX_LEN


def read(history):
    factory = {'pass': PASS_DEFAULT, 'fail': config.DEFAULT_FAIL_TEMPLATE,
               'witness': witness_store.default_template()}
    result = {}
    for kind in KEYS:
        value = history.get_kv('default_template_' + kind, None)
        result[kind] = factory[kind] if value is None else value
    return result


def validate(values):
    if not isinstance(values, dict) or set(values) != set(KEYS):
        raise ValueError('هر سه متن پیش‌فرض باید مشخص شوند.')
    result = {}
    for kind in KEYS:
        value = values[kind]
        if not isinstance(value, str) or not value.strip() or len(value) > MAX_LENGTH:
            raise ValueError(f'متن پیش‌فرض {kind.upper()} باید غیرخالی و حداکثر {MAX_LENGTH} نویسه باشد.')
        result[kind] = value
    return result
