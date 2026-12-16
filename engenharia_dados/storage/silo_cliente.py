# Cliente S3-compativel para Silo (pgsty/silo) e implementação isolada para testes
from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Any, Protocol

from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados


def calcular_sha256_bytes(conteudo: bytes) -> str:
    """Calcula hash SHA-256 hexadecimal deterministico de um payload binario."""
    return hashlib.sha256(conteudo).hexdigest()


def calcular_sha256_arquivo(caminho: Path) -> str:
    """Calcula hash SHA-256 em streaming para suportar arquivos grandes."""
    digest = hashlib.sha256()
    with caminho.open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1024 * 1024), b""):
            digest.update(bloco)
    return digest.hexdigest()


@dataclass(frozen=True)
class ResultadoArmazenamento:
    bucket: str
    chave: str
    sha256: str
    tamanho_bytes: int
    ja_existia: bool

    @property
    def uri_s3(self) -> str:
        return f"s3a://{self.bucket}/{self.chave}"


class ProtocoloStorage(Protocol):
    def garantir_buckets(self, buckets: tuple[str, ...]) -> list[str]: ...

    def enviar_se_ausente(
        self,
        bucket: str,
        chave: str,
        conteudo: bytes,
        *,
        sha256_esperado: str | None = None,
        content_type: str = "application/octet-stream",
    ) -> ResultadoArmazenamento: ...

    def ler_bytes(self, bucket: str, chave: str) -> bytes: ...

    def validar_objeto(self, bucket: str, chave: str, *, sha256: str, tamanho_bytes: int) -> bool: ...


class ClienteStorageLocal:
    """Implementacao local em disco com a mesma semantica S3/idempotente do Silo."""

    def __init__(self, diretorio_base: Path) -> None:
        self.diretorio_base = diretorio_base
        self.diretorio_base.mkdir(parents=True, exist_ok=True)

    def _resolver_caminho(self, bucket: str, chave: str) -> Path:
        if not bucket or "/" in bucket or "\\" in bucket or bucket in {".", ".."}:
            raise ValueError(f"Bucket invalido: '{bucket}'.")
        chave_limpa = chave.lstrip("/")
        raiz = (self.diretorio_base / bucket).resolve()
        caminho = (raiz / chave_limpa).resolve()
        if not caminho.is_relative_to(raiz) or caminho == raiz:
            raise ValueError(f"Chave de objeto invalida: '{chave}'.")
        return caminho

    def garantir_buckets(self, buckets: tuple[str, ...]) -> list[str]:
        criados: list[str] = []
        for bucket in buckets:
            destino = self.diretorio_base / bucket
            if not destino.exists():
                destino.mkdir(parents=True, exist_ok=True)
                criados.append(bucket)
        return criados

    def enviar_se_ausente(
        self,
        bucket: str,
        chave: str,
        conteudo: bytes,
        *,
        sha256_esperado: str | None = None,
        content_type: str = "application/octet-stream",
    ) -> ResultadoArmazenamento:
        del content_type
        sha256 = calcular_sha256_bytes(conteudo)
        if sha256_esperado and sha256 != sha256_esperado:
            raise ValueError(f"Integridade falhou para '{chave}': SHA-256 divergente.")

        destino = self._resolver_caminho(bucket, chave)
        if destino.exists():
            return ResultadoArmazenamento(
                bucket=bucket,
                chave=chave,
                sha256=sha256,
                tamanho_bytes=len(conteudo),
                ja_existia=True,
            )

        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(conteudo)
        return ResultadoArmazenamento(
            bucket=bucket,
            chave=chave,
            sha256=sha256,
            tamanho_bytes=len(conteudo),
            ja_existia=False,
        )

    def ler_bytes(self, bucket: str, chave: str) -> bytes:
        return self._resolver_caminho(bucket, chave).read_bytes()

    def validar_objeto(self, bucket: str, chave: str, *, sha256: str, tamanho_bytes: int) -> bool:
        arquivo = self._resolver_caminho(bucket, chave)
        return arquivo.is_file() and arquivo.stat().st_size == tamanho_bytes and calcular_sha256_bytes(arquivo.read_bytes()) == sha256

    def verificar_conexao(self) -> tuple[bool, str]:
        if self.diretorio_base.exists() and self.diretorio_base.is_dir():
            return True, "Armazenamento local ativo"
        return False, "Diretório de armazenamento local indisponível."


class ClienteSilo:
    """Cliente S3 compativel com Silo (pgsty/silo) usando boto3 e escrita idempotente."""

    def __init__(self, config: ConfiguracaoDados | None = None) -> None:
        self.config = config or carregar_configuracao_dados()
        import boto3
        from botocore.config import Config

        self._s3: Any = boto3.client(
            "s3",
            endpoint_url=self.config.silo_endpoint,
            aws_access_key_id=self.config.silo_access_key,
            aws_secret_access_key=self.config.silo_secret_key.get_secret_value(),
            region_name=self.config.silo_region,
            config=Config(s3={"addressing_style": "path"}, connect_timeout=5,
                read_timeout=self.config.pipeline_http_timeout_seconds, retries={"max_attempts": 1}),
        )

    def garantir_buckets(self, buckets: tuple[str, ...] | None = None) -> list[str]:
        from botocore.exceptions import ClientError

        alvos = buckets or self.config.todos_buckets
        criados: list[str] = []
        for bucket in alvos:
            try:
                self._s3.head_bucket(Bucket=bucket)
            except ClientError:
                self._s3.create_bucket(Bucket=bucket)
                criados.append(bucket)
        return criados

    def objeto_existe(self, bucket: str, chave: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self._s3.head_object(Bucket=bucket, Key=chave)
            return True
        except ClientError:
            return False

    def enviar_se_ausente(
        self,
        bucket: str,
        chave: str,
        conteudo: bytes,
        *,
        sha256_esperado: str | None = None,
        content_type: str = "application/octet-stream",
    ) -> ResultadoArmazenamento:
        sha256 = calcular_sha256_bytes(conteudo)
        if sha256_esperado and sha256 != sha256_esperado:
            raise ValueError(f"Integridade falhou para '{chave}': SHA-256 divergente.")

        if self.objeto_existe(bucket, chave):
            return ResultadoArmazenamento(
                bucket=bucket,
                chave=chave,
                sha256=sha256,
                tamanho_bytes=len(conteudo),
                ja_existia=True,
            )

        self._s3.put_object(
            Bucket=bucket,
            Key=chave,
            Body=conteudo,
            ContentType=content_type,
            Metadata={"sha256": sha256},
        )
        return ResultadoArmazenamento(
            bucket=bucket,
            chave=chave,
            sha256=sha256,
            tamanho_bytes=len(conteudo),
            ja_existia=False,
        )

    def ler_bytes(self, bucket: str, chave: str) -> bytes:
        resposta = self._s3.get_object(Bucket=bucket, Key=chave)
        return bytes(resposta["Body"].read())

    def validar_objeto(self, bucket: str, chave: str, *, sha256: str, tamanho_bytes: int) -> bool:
        metadata = self._s3.head_object(Bucket=bucket, Key=chave)
        return metadata['ContentLength'] == tamanho_bytes and metadata.get('Metadata', {}).get('sha256') == sha256

    def verificar_conexao(self) -> tuple[bool, str]:
        try:
            self._s3.list_buckets()
            return True, "Conectado"
        except Exception as exc:
            return False, f"Armazenamento de arquivos (Silo) indisponível ({type(exc).__name__})."
