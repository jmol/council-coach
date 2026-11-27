"""PII Anonymization module using Microsoft Presidio.

Provides placeholder-based anonymization that is reversible:
- Detects PII entities in text (names, emails, phone numbers, etc.)
- Replaces them with consistent placeholders (<PERSON_1>, <EMAIL_1>, etc.)
- Maintains a per-chat mapping so the same PII always gets the same placeholder
- De-anonymizes LLM responses by restoring original values

Supports English and German text analysis.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
import logging
import re

logger = logging.getLogger(__name__)


@dataclass
class AnonymizationResult:
    """Result of anonymizing a text."""
    anonymized_text: str
    mapping: Dict[str, str]  # {"<PERSON_1>": "John Smith", "<EMAIL_1>": "john@example.com"}
    entity_count: int = 0


@dataclass
class ChatPiiMapping:
    """Persistent PII mapping for a chat session.
    
    Stored as JSON in the Chat.pii_mapping column.
    The 'forward' dict maps original PII values to placeholders.
    The 'counters' dict tracks the next number for each entity type.
    """
    forward: Dict[str, str] = field(default_factory=dict)   # "John Smith" -> "<PERSON_1>"
    counters: Dict[str, int] = field(default_factory=dict)   # "PERSON" -> 2

    def get_or_assign_placeholder(self, original: str, entity_type: str) -> str:
        """Get existing placeholder for this PII value, or assign a new one."""
        if original in self.forward:
            return self.forward[original]
        
        # Assign new placeholder
        counter = self.counters.get(entity_type, 0) + 1
        self.counters[entity_type] = counter
        placeholder = f"<{entity_type}_{counter}>"
        self.forward[original] = placeholder
        return placeholder

    @property
    def reverse(self) -> Dict[str, str]:
        """Compute reverse mapping: placeholder -> original value."""
        return {v: k for k, v in self.forward.items()}

    def to_dict(self) -> dict:
        """Serialize for JSON storage in database."""
        return {
            "forward": self.forward,
            "counters": self.counters
        }

    @classmethod
    def from_dict(cls, data: Any) -> "ChatPiiMapping":
        """Deserialize from database JSON or JSON string."""
        if not data:
            return cls()
        if isinstance(data, str):
            import json
            try:
                data = json.loads(data)
            except Exception:
                logger.error(f"Failed to parse pii_mapping string from database: {data}")
                return cls()
        if not isinstance(data, dict):
            return cls()
        return cls(
            forward=data.get("forward", {}),
            counters=data.get("counters", {})
        )


class MockRecognizerResult:
    """Mock result class resembling Presidio's RecognizerResult."""
    def __init__(self, start: int, end: int, entity_type: str, score: float):
        self.start = start
        self.end = end
        self.entity_type = entity_type
        self.score = score

    def __repr__(self):
        return f"MockRecognizerResult(start={self.start}, end={self.end}, entity_type='{self.entity_type}', score={self.score})"


class PresidioAnonymizer:
    """Wraps Presidio analyzer + anonymizer with placeholder-based reversibility.
    
    Initialized lazily — spaCy models are only loaded when first needed.
    Supports dual-language analysis (EN + DE).
    """

    def __init__(self, entities: List[str], languages: List[str], score_threshold: float):
        self.entities = entities
        self.languages = languages
        self.score_threshold = score_threshold
        
        # Split entities: Presidio handles regex; LLM handles NER
        self.ner_entities = {"PERSON", "LOCATION", "ORGANIZATION"}
        self.presidio_entities = [e for e in entities if e not in self.ner_entities]
        
        self._analyzer = None
        self._initialized = False

    def _ensure_initialized(self):
        """Lazy initialization — loads spaCy models on first use."""
        if self._initialized:
            return

        try:
            from presidio_analyzer import AnalyzerEngine, PatternRecognizer, Pattern
            from presidio_analyzer.nlp_engine import NlpEngineProvider

            # Configure multi-language NLP engine
            models = []
            for lang in self.languages:
                if lang == "en":
                    models.append({"lang_code": "en", "model_name": "en_core_web_sm"})
                elif lang == "de":
                    models.append({"lang_code": "de", "model_name": "de_core_news_sm"})
                else:
                    logger.warning(f"Unsupported language '{lang}', skipping")

            if not models:
                raise ValueError("No valid language models configured")

            configuration = {
                "nlp_engine_name": "spacy",
                "models": models
            }
            provider = NlpEngineProvider(nlp_configuration=configuration)
            nlp_engine = provider.create_engine()

            self._analyzer = AnalyzerEngine(
                nlp_engine=nlp_engine,
                supported_languages=[m["lang_code"] for m in models]
            )

            # Add custom ORGANIZATION recognizer for company names.
            # Presidio's default spaCy NER detects ORG entities but doesn't map them
            # to a Presidio entity type. This recognizer bridges that gap.
            # We use a SpacyRecognizer approach by adding a custom recognizer that
            # leverages the ORG label from spaCy's NER.
            try:
                from presidio_analyzer import EntityRecognizer, RecognizerResult
                
                class OrganizationRecognizer(EntityRecognizer):
                    """Recognizer that maps spaCy's ORG NER label to ORGANIZATION entity."""
                    
                    ENTITIES = ["ORGANIZATION"]
                    
                    def __init__(self):
                        super().__init__(
                            supported_entities=self.ENTITIES,
                            supported_language="en",
                            name="OrganizationRecognizer"
                        )
                    
                    def load(self):
                        """No additional loading needed — uses spaCy NER from the shared engine."""
                        pass
                    
                    def analyze(self, text, entities, nlp_artifacts=None, regex_flags=None):
                        results = []
                        if nlp_artifacts and nlp_artifacts.entities:
                            for ent in nlp_artifacts.entities:
                                if ent.label_ == "ORG":
                                    results.append(
                                        RecognizerResult(
                                            entity_type="ORGANIZATION",
                                            start=ent.start_char,
                                            end=ent.end_char,
                                            score=0.85
                                        )
                                    )
                        return results

                # Register for each supported language
                for lang in [m["lang_code"] for m in models]:
                    org_recognizer = OrganizationRecognizer()
                    org_recognizer.supported_language = lang
                    org_recognizer.name = f"OrganizationRecognizer_{lang}"
                    self._analyzer.registry.add_recognizer(org_recognizer)
                
                logger.info("Custom ORGANIZATION recognizer registered for all languages")
            except Exception as e:
                logger.warning(f"Could not register ORGANIZATION recognizer: {e}")

            self._initialized = True
            logger.info(f"Presidio anonymizer initialized with languages: {[m['lang_code'] for m in models]}")

        except ImportError as e:
            logger.error(f"Presidio not installed. Install with: pip install presidio-analyzer presidio-anonymizer")
            raise
        except Exception as e:
            logger.error(f"Failed to initialize Presidio: {e}")
            raise

    async def _detect_pii_in_chunk(self, chunk_text: str, active_ner: List[str]) -> List[Dict[str, str]]:
        """Query LLM to identify PII entities in a single text chunk."""
        # Only query if there's alphabetic text
        if not chunk_text or not any(c.isalpha() for c in chunk_text):
            return []

        from .openrouter import query_model
        import json

        prompt = (
            f"You are a highly accurate PII (Personally Identifiable Information) detector.\n"
            f"Analyze the following text and identify all instances of the following entity types: {', '.join(active_ner)}.\n\n"
            f"Entity descriptions:\n"
            f"- PERSON: Individual names of people (e.g., 'Janos', 'Alice Cooper')\n"
            f"- LOCATION: Cities, countries, states, physical addresses, or landmarks (e.g., 'Berlin', 'Europe', 'Main Street')\n"
            f"- ORGANIZATION: Companies, institutions, government bodies, schools (e.g., 'Google', 'Microsoft', 'UN')\n\n"
            f"CRITICAL RULES:\n"
            f"1. In German, ALL nouns are capitalized. Do NOT identify normal common German nouns (e.g., 'Gefühl', 'Entscheidung', 'Liebe', 'Ehe', 'Partnerschaft', 'Haus') as entities. Only identify actual names of persons, locations, or organizations.\n"
            f"2. Extract the exact text substring as it appears in the source text.\n"
            f"3. Return ONLY a JSON array of objects. Each object MUST have exactly two keys: 'text' (the exact substring) and 'type' (one of: {', '.join(active_ner)}).\n\n"
            f"Example output format:\n"
            f"[\n"
            f"  {{\"text\": \"Janos\", \"type\": \"PERSON\"}},\n"
            f"  {{\"text\": \"Berlin\", \"type\": \"LOCATION\"}}\n"
            f"]\n\n"
        )
        # Fix backslash character inside f-string for python 3.11 compatibility:
        prompt += (
            f"Source Text:\n"
            f"\"\"\"\n"
            f"{chunk_text}\n"
            f"\"\"\""
        )

        messages = [
            {
                "role": "system",
                "content": "You are a specialized PII entity extractor. You output ONLY clean JSON arrays of identified PII, or an empty array [] if none are found. Do not write explanation, introductory or concluding text, or markdown code blocks."
            },
            {
                "role": "user",
                "content": prompt
            }
        ]

        try:
            # We use google/gemini-2.5-flash as the primary model due to superior recall and large context window
            # Set temperature=0.0 to ensure deterministic, highly accurate extraction
            response = await query_model("google/gemini-2.5-flash", messages, temperature=0.0)
            if not response or not response.get("content") or "error" in response:
                logger.warning(f"Primary Gemini PII detection failed for chunk: {response}. Falling back to gpt-4o-mini.")
                response = await query_model("openai/gpt-4o-mini", messages, temperature=0.0)
                
            if not response or not response.get("content") or "error" in response:
                logger.warning(f"LLM PII detection returned empty or error response for chunk: {response}")
                return []

            content = response["content"].strip()
            # Remove markdown code block formatting if present
            if content.startswith("```"):
                lines = content.splitlines()
                if lines[0].startswith("```"):
                    lines = lines[1:]
                if lines and lines[-1].strip() == "```":
                    lines = lines[:-1]
                content = "\n".join(lines).strip()

            entities_data = json.loads(content)
            if not isinstance(entities_data, list):
                logger.warning("LLM PII detection did not return a JSON list for chunk")
                return []

            return entities_data

        except Exception as e:
            logger.error(f"Error in LLM PII chunk detection: {e}", exc_info=True)
            return []

    async def _detect_pii_with_llm(self, text: str) -> list:
        """Query LLM to identify PERSON, LOCATION, and ORGANIZATION entities.
        
        Chunking is applied to handle long documents (e.g., multi-page files)
        reliably and avoid model context/recall degradation.
        
        Returns a list of MockRecognizerResult objects.
        """
        # Only query if there's alphabetic text
        if not text or not any(c.isalpha() for c in text):
            return []

        # Determine which NER entities to request
        active_ner = [e for e in ["PERSON", "LOCATION", "ORGANIZATION"] if e in self.entities]
        if not active_ner:
            return []

        import asyncio
        import json

        # 1. Chunk the text if it is long
        chunk_size = 4000
        overlap = 400
        chunks = []
        
        if len(text) <= chunk_size:
            chunks.append(text)
        else:
            start = 0
            while start < len(text):
                end = min(start + chunk_size, len(text))
                chunks.append(text[start:end])
                if end == len(text):
                    break
                start += chunk_size - overlap

        # 2. Query LLM on chunks in parallel
        tasks = [self._detect_pii_in_chunk(chunk, active_ner) for chunk in chunks]
        results_lists = await asyncio.gather(*tasks)

        # 3. Deduplicate and collect unique entities
        unique_entities = set()  # Set of (entity_text_clean, entity_type)
        for entity_list in results_lists:
            for item in entity_list:
                entity_text = item.get("text")
                entity_type = item.get("type")
                if entity_text and entity_type and entity_type in active_ner:
                    # Strip any surrounding whitespace or quotes the LLM might have returned
                    entity_text_clean = entity_text.strip().strip('"').strip("'")
                    if entity_text_clean:
                        unique_entities.add((entity_text_clean, entity_type))

        logger.info(f"LLM PII detection found {len(unique_entities)} unique PII entities across {len(chunks)} chunks")

        # 4. Map the identified unique entities back to their occurrences in the main text
        results = []
        for entity_text, entity_type in unique_entities:
            escaped = re.escape(entity_text)
            pattern_str = ""
            if entity_text[0].isalnum():
                pattern_str += r'\b'
            pattern_str += escaped
            if entity_text[-1].isalnum():
                pattern_str += r'\b'

            try:
                pattern = re.compile(pattern_str)
                matches = list(pattern.finditer(text))
            except re.error:
                pattern = re.compile(escaped)
                matches = list(pattern.finditer(text))

            if not matches:
                pattern = re.compile(escaped)
                matches = list(pattern.finditer(text))

            for match in matches:
                results.append(
                    MockRecognizerResult(
                        start=match.start(),
                        end=match.end(),
                        entity_type=entity_type,
                        score=0.95  # High confidence
                    )
                )

        return results

    async def analyze_text(self, text: str) -> list:
        """Run Presidio analyzer and LLM detector on text.
        
        Merges results, keeping the highest confidence score for overlapping spans.
        """
        all_results = []
        
        # 1. Run Presidio for regex-based entities
        if self.presidio_entities:
            self._ensure_initialized()
            for lang in self.languages:
                try:
                    results = self._analyzer.analyze(
                        text=text,
                        entities=self.presidio_entities,
                        language=lang,
                        score_threshold=self.score_threshold
                    )
                    all_results.extend(results)
                except Exception as e:
                    logger.warning(f"Presidio analysis failed for language '{lang}': {e}")
        
        # 2. Run LLM for PERSON, LOCATION, ORGANIZATION
        llm_results = await self._detect_pii_with_llm(text)
        all_results.extend(llm_results)

        # Deduplicate overlapping spans — keep highest score
        all_results = self._deduplicate_results(all_results)

        # Sort by position (start index) for consistent placeholder assignment
        all_results.sort(key=lambda r: r.start)
        return all_results

    def _deduplicate_results(self, results: list) -> list:
        """Remove overlapping entity detections, keeping the highest-scoring one."""
        if not results:
            return results

        # Sort by score descending so we keep higher-confidence results
        sorted_results = sorted(results, key=lambda r: r.score, reverse=True)
        kept = []
        
        for candidate in sorted_results:
            # Check if this candidate overlaps with any already-kept result
            overlaps = False
            for kept_result in kept:
                if (candidate.start < kept_result.end and candidate.end > kept_result.start):
                    overlaps = True
                    break
            if not overlaps:
                kept.append(candidate)
        
        return kept

    async def anonymize(self, text: str, chat_mapping: Optional[ChatPiiMapping] = None) -> Tuple[AnonymizationResult, ChatPiiMapping]:
        """Detect and anonymize PII in text.
        
        Args:
            text: The text to anonymize.
            chat_mapping: Existing per-chat mapping to reuse placeholders.
                         If None, a fresh mapping is created.
        
        Returns:
            Tuple of (AnonymizationResult, updated ChatPiiMapping).
        """
        if chat_mapping is None:
            chat_mapping = ChatPiiMapping()

        # Analyze text for PII
        analyzer_results = await self.analyze_text(text)

        if not analyzer_results:
            return AnonymizationResult(
                anonymized_text=text,
                mapping={},
                entity_count=0
            ), chat_mapping

        # Sort results by start position in reverse order so we can replace
        # from the end of the string without invalidating earlier positions
        sorted_results = sorted(analyzer_results, key=lambda r: r.start, reverse=True)

        anonymized_text = text
        result_mapping = {}  # placeholder -> original for this specific call

        for result in sorted_results:
            original_value = text[result.start:result.end]
            placeholder = chat_mapping.get_or_assign_placeholder(
                original_value, result.entity_type
            )
            result_mapping[placeholder] = original_value
            anonymized_text = (
                anonymized_text[:result.start] + placeholder + anonymized_text[result.end:]
            )

        return AnonymizationResult(
            anonymized_text=anonymized_text,
            mapping=result_mapping,
            entity_count=len(result_mapping)
        ), chat_mapping

    async def anonymize_history(
        self, 
        history: List[Dict[str, str]], 
        chat_mapping: Optional[ChatPiiMapping] = None
    ) -> Tuple[List[Dict[str, str]], ChatPiiMapping]:
        """Anonymize all messages in conversation history.
        
        Uses the same chat_mapping to ensure consistent placeholders
        across the entire conversation.
        
        Args:
            history: List of {"role": "user"|"assistant", "content": "..."} dicts.
            chat_mapping: Existing per-chat mapping.
        
        Returns:
            Tuple of (anonymized history, updated ChatPiiMapping).
        """
        if chat_mapping is None:
            chat_mapping = ChatPiiMapping()

        anonymized_history = []
        for msg in history:
            anon_result, chat_mapping = await self.anonymize(
                msg["content"], chat_mapping
            )
            anonymized_history.append({
                "role": msg["role"],
                "content": anon_result.anonymized_text
            })

        return anonymized_history, chat_mapping

    @staticmethod
    def deanonymize(text: str, mapping: Dict[str, str]) -> str:
        """Replace all placeholders back with original values.
        
        Args:
            text: Text containing placeholders like <PERSON_1>, <EMAIL_1>.
            mapping: Dict mapping placeholders to original values.
        
        Returns:
            Text with original PII values restored.
        """
        if not mapping:
            return text

        result = text
        # Sort by placeholder length descending to avoid partial replacements
        # e.g., replace <PERSON_10> before <PERSON_1>
        for placeholder in sorted(mapping.keys(), key=len, reverse=True):
            result = result.replace(placeholder, mapping[placeholder])

        return result

    # MIME types that contain readable text we can anonymize
    TEXT_MIME_PREFIXES = ("text/",)
    TEXT_MIME_EXACT = (
        "application/json", "application/xml", "application/csv",
        "application/x-yaml", "application/yaml",
    )
    # File extensions that are known text formats — used as a fallback when
    # the browser reports a generic MIME type (e.g. application/octet-stream)
    TEXT_FILE_EXTENSIONS = {
        ".md", ".markdown", ".mdown", ".mkd",  # Markdown
        ".txt", ".text", ".log",                # Plain text / logs
        ".csv", ".tsv",                         # Tabular
        ".json", ".jsonl", ".ndjson",           # JSON
        ".xml", ".html", ".htm", ".xhtml",      # Markup
        ".yaml", ".yml",                        # YAML
        ".rst", ".adoc", ".asciidoc",           # Other doc formats
        ".ini", ".cfg", ".conf", ".toml",       # Config files
        ".env", ".properties",                  # Environment / properties
        ".py", ".js", ".ts", ".jsx", ".tsx",    # Source code
        ".java", ".kt", ".go", ".rs", ".rb",
        ".c", ".cpp", ".h", ".hpp", ".cs",
        ".sh", ".bash", ".zsh", ".bat", ".ps1",
        ".sql", ".r", ".swift", ".dart",
        ".css", ".scss", ".less", ".sass",
    }

    @classmethod
    def _is_text_mime(cls, mime_type: str, filename: str = "") -> bool:
        """Check if a MIME type represents readable text content.

        Falls back to file-extension detection when the MIME type is missing
        or generic (e.g. ``application/octet-stream``), which commonly happens
        for ``.md`` files on many browsers.
        """
        mime_lower = (mime_type or "").lower()

        # 1. Explicit MIME match
        if any(mime_lower.startswith(prefix) for prefix in cls.TEXT_MIME_PREFIXES):
            return True
        if mime_lower in cls.TEXT_MIME_EXACT:
            return True

        # 2. Fallback: check file extension when MIME is absent or generic
        if not mime_lower or mime_lower == "application/octet-stream":
            if filename:
                import os
                ext = os.path.splitext(filename)[1].lower()
                return ext in cls.TEXT_FILE_EXTENSIONS

        return False

    async def anonymize_attachments(
        self,
        attachments: List[Dict[str, Any]],
        chat_mapping: Optional[ChatPiiMapping] = None
    ) -> Tuple[List[Dict[str, Any]], ChatPiiMapping, int]:
        """Anonymize PII in text-based file attachments.

        Decodes base64 text files, runs PII detection, replaces entities
        with placeholders, re-encodes to base64, and returns the modified
        attachment list.  Non-text attachments (images, PDFs, binary files)
        are passed through unchanged.

        Args:
            attachments: List of dicts with keys 'data' (base64), 'mime_type', 'name'.
            chat_mapping: Existing per-chat mapping for placeholder consistency.

        Returns:
            Tuple of (anonymized attachments list, updated ChatPiiMapping,
                       total entity count across all files).
        """
        import base64

        if chat_mapping is None:
            chat_mapping = ChatPiiMapping()

        anonymized = []
        total_entities = 0

        for att in attachments:
            mime = att.get("mime_type", "") or ""
            data = att.get("data", "")

            if not self._is_text_mime(mime, att.get("name", "")) or not data:
                # Non-text file — pass through unchanged
                anonymized.append(att)
                continue

            try:
                # Decode base64 → text
                raw_bytes = base64.b64decode(data)
                # Try UTF-8 first, fall back to latin-1 (never fails)
                try:
                    text_content = raw_bytes.decode("utf-8")
                except UnicodeDecodeError:
                    text_content = raw_bytes.decode("latin-1")

                # Anonymize the text content
                anon_result, chat_mapping = await self.anonymize(text_content, chat_mapping)
                total_entities += anon_result.entity_count

                # Re-encode to base64
                anon_bytes = anon_result.anonymized_text.encode("utf-8")
                anon_b64 = base64.b64encode(anon_bytes).decode("ascii")

                anonymized.append({
                    **att,
                    "data": anon_b64
                })
                if anon_result.entity_count > 0:
                    logger.info(
                        f"Anonymized {anon_result.entity_count} entities in "
                        f"attachment '{att.get('name', 'unknown')}'"
                    )
            except Exception as e:
                logger.warning(
                    f"Failed to anonymize attachment '{att.get('name', 'unknown')}': {e}. "
                    "Passing through unchanged."
                )
                anonymized.append(att)

        return anonymized, chat_mapping, total_entities


# --- Module-level singleton (lazy-initialized) ---

_anonymizer: Optional[PresidioAnonymizer] = None


def get_anonymizer() -> PresidioAnonymizer:
    """Get or create the module-level Presidio anonymizer singleton.
    
    Lazy initialization — the spaCy models are only loaded on first call.
    This avoids startup overhead when anonymization is disabled.
    """
    global _anonymizer
    if _anonymizer is None:
        from .config import (
            ANONYMIZER_ENTITIES, ANONYMIZER_LANGUAGES,
            ANONYMIZER_SCORE_THRESHOLD
        )
        _anonymizer = PresidioAnonymizer(
            entities=ANONYMIZER_ENTITIES,
            languages=ANONYMIZER_LANGUAGES,
            score_threshold=ANONYMIZER_SCORE_THRESHOLD
        )
    return _anonymizer
