from abc import ABC, abstractmethod

class BaseNormalizer(ABC):
    @abstractmethod
    def normalize(self, raw):
        pass

    def normalize_many(self, raw) -> list:
        """默认一进一出：多指标原覆盖"""
        return [self.normalize(raw)]
