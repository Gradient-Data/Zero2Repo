# feature: F04
from F03_helpers import TRANSFER_DRIVER, execute_transfers


def execute_metadata(tmp_path, cases):
    driver = TRANSFER_DRIVER.replace(
        'case transferIs[velqora.TypeError](err):',
        'case transferIs[velqora.CannotStoreScopedAccountInMeta](err): return "CannotStoreScopedAccountInMeta"\n case transferIs[velqora.TypeError](err):',
    )
    return execute_transfers(tmp_path, cases, driver_source=driver)
