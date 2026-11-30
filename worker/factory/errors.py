class FactoryError(Exception):
    """基底。retryable=False なら再試行せず失敗/保留。"""
    retryable = True

class HoldForReview(FactoryError):
    """人間確認が必要（停止理由を管理画面に表示）。"""
    retryable = False
    def __init__(self, reason: str, detail: dict | None = None):
        super().__init__(reason); self.reason = reason; self.detail = detail or {}

class BudgetExceeded(HoldForReview):
    def __init__(self, detail: dict | None = None): super().__init__("AI予算が上限に達したため生成を停止しました", detail)

class DriveFull(HoldForReview):
    def __init__(self, detail: dict | None = None): super().__init__("Google Driveの空き容量が不足しています。容量を確保して再開してください", detail)

class AuthExpired(HoldForReview):
    def __init__(self, service: str): super().__init__(f"{service}の認証が切れています。管理画面から再接続してください", {"service": service})

class RateLimited(FactoryError):
    retryable = True

class PermanentError(FactoryError):
    retryable = False
