"""Shared non-production test configuration."""

import os


TEST_PASSWORD = "TestSuiteOnly@123"
os.environ["INVENTORY_SEED_PASSWORD"] = TEST_PASSWORD
