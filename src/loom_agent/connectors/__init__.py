"""Read-only connector adapters with effect manifests."""

from .dingtalk import DingTalkConnector, DingTalkDraft, DingTalkManifest
from .feishu import FeishuConnector, FeishuDraft, FeishuManifest
from .imap import ImapConnector, ImapManifest, MailDraft, MailMaterial
from .relay import DeviceBridge, RouteOnlyRelay

__all__ = ["DeviceBridge", "DingTalkConnector", "DingTalkDraft", "DingTalkManifest", "FeishuConnector", "FeishuDraft", "FeishuManifest", "ImapConnector", "ImapManifest", "MailDraft", "MailMaterial", "RouteOnlyRelay"]
