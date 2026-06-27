from typing import Optional

from langchain_core.embeddings import Embeddings

from app.clients.tei_embeddings import TEIEmbeddings
from app.conf.app_config import EmbeddingConfig, app_config


class EmbeddingClientManager:
    def __init__(self, config: EmbeddingConfig):
        self.embeddings: Optional[Embeddings] = None
        self.config = config

    def _get_url(self) -> str:
        return f"http://{self.config.host}:{self.config.port}"

    def init(self):
        self.embeddings = TEIEmbeddings(base_url=self._get_url())


embedding_client_manager = EmbeddingClientManager(app_config.embedding)
