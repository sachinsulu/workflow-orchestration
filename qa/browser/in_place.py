"""Verify that a status save refreshes data without navigating the document."""
from contextlib import contextmanager

from playwright.sync_api import expect


@contextmanager
def in_place(page):
    shell = page.locator("main").element_handle()
    previous = page.locator(".queue, #board-content").element_handle()
    yield
    page.wait_for_function("previous => !previous.isConnected", arg=previous)
    assert shell.evaluate("node => node.isConnected")
    expect(page.locator(".queue, #board-content")).to_be_visible()
