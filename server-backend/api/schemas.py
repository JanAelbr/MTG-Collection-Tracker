from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class SettingsUpdate(BaseModel):
    priceStrategy: str | None = None
    favoritesCardsPriceStrategy: str | None = None
    favoritesArtStylesPriceStrategy: str | None = None
    sellPriceStrategy: str | None = None
    favoriteSets: list[str] | None = None
    favoriteCards: list[dict] | None = None
    favoriteArtStyles: list[dict] | None = None
    pageSize: int | None = Field(default=None, ge=25, le=100)
    collectionCardScale: int | None = Field(default=None, ge=75, le=250)
    collectionPriceTileTint: bool | None = None
    setSortMode: str | None = None
    defaultStorageLocation: str | None = None


class FavoriteCardToggle(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    collectorNumber: str = Field(min_length=1, max_length=32)
    finish: int = Field(ge=0, le=2)


class FavoriteArtStyleToggle(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    artStyle: str = Field(min_length=1, max_length=120)


class FavoriteCardsReorder(BaseModel):
    cards: list[FavoriteCardToggle] = Field(default_factory=list)


class FavoriteArtStylesReorder(BaseModel):
    artStyles: list[FavoriteArtStyleToggle] = Field(default_factory=list)


class StorageLocationCreate(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    locationType: str = Field(default="storage", pattern="^(storage|binder)$")


class StorageLocationUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)


class StorageBreakdownSnapshotCreate(BaseModel):
    note: str = Field(default="", max_length=200)


def _resolve_finish_field(values: dict) -> dict:
    if values.get("finish") is not None:
        return values
    foil = values.get("foil")
    if foil is not None:
        values["finish"] = foil
        return values
    raise ValueError("finish or foil is required")


class OwnershipUpdate(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    collectorNumber: str = Field(min_length=1, max_length=32)
    finish: int | None = Field(default=None, ge=0, le=2)
    foil: int | None = Field(default=None, ge=0, le=2)
    owned: bool
    purchaseValue: float | None = None

    @model_validator(mode="before")
    @classmethod
    def resolve_finish(cls, values):
        if isinstance(values, dict):
            return _resolve_finish_field(values)
        return values


class OwnershipFinishChange(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    collectorNumber: str = Field(min_length=1, max_length=32)
    fromFinish: int | None = Field(default=None, ge=0, le=2)
    toFinish: int | None = Field(default=None, ge=0, le=2)
    fromFoil: int | None = Field(default=None, ge=0, le=2)
    toFoil: int | None = Field(default=None, ge=0, le=2)

    @model_validator(mode="before")
    @classmethod
    def resolve_finishes(cls, values):
        if not isinstance(values, dict):
            return values
        if values.get("fromFinish") is None and values.get("fromFoil") is not None:
            values["fromFinish"] = values["fromFoil"]
        if values.get("toFinish") is None and values.get("toFoil") is not None:
            values["toFinish"] = values["toFoil"]
        if values.get("fromFinish") is None or values.get("toFinish") is None:
            raise ValueError("fromFinish and toFinish are required")
        return values


class OwnershipBulkItem(BaseModel):
    collectorNumber: str = Field(min_length=1, max_length=32)
    finish: int | None = Field(default=None, ge=0, le=2)
    foil: int | None = Field(default=None, ge=0, le=2)
    owned: bool
    purchaseValue: float | None = None

    @model_validator(mode="before")
    @classmethod
    def resolve_finish(cls, values):
        if isinstance(values, dict):
            return _resolve_finish_field(values)
        return values


class OwnershipBulkUpdate(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    items: list[OwnershipBulkItem] = Field(min_length=1)


class BulkAssignItem(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    collectorNumber: str = Field(min_length=1, max_length=32)
    finish: int | None = Field(default=None, ge=0, le=2)
    foil: int | None = Field(default=None, ge=0, le=2)

    @model_validator(mode="before")
    @classmethod
    def resolve_finish(cls, values):
        if isinstance(values, dict):
            return _resolve_finish_field(values)
        return values


class BulkAssignStorage(BaseModel):
    locationSlug: str = Field(min_length=1, max_length=120)
    items: list[BulkAssignItem] = Field(min_length=1)


class CopyAdjust(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    collectorNumber: str = Field(min_length=1, max_length=32)
    finish: int | None = Field(default=None, ge=0, le=2)
    foil: int | None = Field(default=None, ge=0, le=2)
    delta: int = Field(ge=-1, le=1)
    locationSlug: str | None = Field(default=None, max_length=120)

    @model_validator(mode="before")
    @classmethod
    def resolve_finish(cls, values):
        if isinstance(values, dict):
            return _resolve_finish_field(values)
        return values


class CopyStorageUpdate(BaseModel):
    locationSlug: str = Field(min_length=1, max_length=120)


class CopyInstanceUpdate(BaseModel):
    purchaseValue: float | None = Field(default=None, ge=0)
    finish: int | None = Field(default=None, ge=0, le=2)
    locationSlug: str | None = Field(default=None, max_length=120)


class CopyAllocationItem(BaseModel):
    locationSlug: str = Field(min_length=1, max_length=120)
    count: int = Field(ge=0, le=99)


class SetCopyAllocations(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    collectorNumber: str = Field(min_length=1, max_length=32)
    finish: int | None = Field(default=None, ge=0, le=2)
    foil: int | None = Field(default=None, ge=0, le=2)
    allocations: list[CopyAllocationItem] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def resolve_finish(cls, values):
        if isinstance(values, dict):
            return _resolve_finish_field(values)
        return values


class ManagerSetCreate(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)


class ArtStyleRule(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    all: bool | None = None
    firstNumber: int | None = None
    lastNumber: int | None = None
    prefix: str | None = Field(default=None, max_length=16)
    suffix: str | None = Field(default=None, max_length=16)


class ArtStyleRulesUpdate(BaseModel):
    rules: list[ArtStyleRule] = Field(min_length=1)


class DeckCardAdd(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    collectorNumber: str = Field(min_length=1, max_length=32)
    finish: int | None = Field(default=None, ge=0, le=2)
    foil: int | None = Field(default=None, ge=0, le=2)
    section: str = Field(default="main", min_length=1, max_length=16)
    qty: int = Field(default=1, ge=1, le=99)

    @model_validator(mode="before")
    @classmethod
    def resolve_finish(cls, values):
        if isinstance(values, dict):
            return _resolve_finish_field(values)
        return values


class DeckCardRemove(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    collectorNumber: str = Field(min_length=1, max_length=32)
    finish: int | None = Field(default=None, ge=0, le=2)
    foil: int | None = Field(default=None, ge=0, le=2)
    section: str = Field(default="main", min_length=1, max_length=16)
    qty: int = Field(default=1, ge=1, le=99)

    @model_validator(mode="before")
    @classmethod
    def resolve_finish(cls, values):
        if isinstance(values, dict):
            return _resolve_finish_field(values)
        return values


class DeckCardQtyAdjust(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    collectorNumber: str = Field(min_length=1, max_length=32)
    finish: int | None = Field(default=None, ge=0, le=2)
    foil: int | None = Field(default=None, ge=0, le=2)
    section: str = Field(default="main", min_length=1, max_length=16)
    delta: int = Field(ge=-1, le=1)

    @model_validator(mode="before")
    @classmethod
    def resolve_finish(cls, values):
        if isinstance(values, dict):
            return _resolve_finish_field(values)
        return values


class DeckCardOwnedUpdate(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    collectorNumber: str = Field(min_length=1, max_length=32)
    finish: int | None = Field(default=None, ge=0, le=2)
    foil: int | None = Field(default=None, ge=0, le=2)
    section: str = Field(default="main", min_length=1, max_length=16)
    owned: bool

    @model_validator(mode="before")
    @classmethod
    def resolve_finish(cls, values):
        if isinstance(values, dict):
            return _resolve_finish_field(values)
        return values


class DeckCardSectionMove(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    collectorNumber: str = Field(min_length=1, max_length=32)
    finish: int | None = Field(default=None, ge=0, le=2)
    foil: int | None = Field(default=None, ge=0, le=2)
    fromSection: str = Field(default="main", min_length=1, max_length=16)
    toSection: str = Field(min_length=1, max_length=16)

    @model_validator(mode="before")
    @classmethod
    def resolve_finish(cls, values):
        if isinstance(values, dict):
            return _resolve_finish_field(values)
        return values


class DeckCardSwapSide(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    collectorNumber: str = Field(min_length=1, max_length=32)
    finish: int | None = Field(default=None, ge=0, le=2)
    foil: int | None = Field(default=None, ge=0, le=2)
    section: str = Field(default="main", min_length=1, max_length=16)
    qty: int = Field(default=1, ge=1, le=99)

    @model_validator(mode="before")
    @classmethod
    def resolve_finish(cls, values):
        if isinstance(values, dict):
            return _resolve_finish_field(values)
        return values


class DeckCardSwapAdd(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    collectorNumber: str = Field(min_length=1, max_length=32)
    finish: int | None = Field(default=None, ge=0, le=2)
    foil: int | None = Field(default=None, ge=0, le=2)

    @model_validator(mode="before")
    @classmethod
    def resolve_finish(cls, values):
        if isinstance(values, dict):
            return _resolve_finish_field(values)
        return values


class DeckCardSwap(BaseModel):
    remove: DeckCardSwapSide
    add: DeckCardSwapAdd
    destinationStorageLocation: str | None = Field(default=None, max_length=64)


class DeckRename(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class DeckCreateCard(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    collectorNumber: str = Field(min_length=1, max_length=32)
    finish: int | None = Field(default=None, ge=0, le=2)
    foil: int | None = Field(default=None, ge=0, le=2)

    @model_validator(mode="before")
    @classmethod
    def resolve_finish(cls, values):
        if isinstance(values, dict):
            return _resolve_finish_field(values)
        return values


class DeckCreate(BaseModel):
    format: str = Field(default="commander", min_length=1, max_length=32)
    name: str | None = Field(default=None, max_length=120)
    commanders: list[DeckCreateCard] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def validate_create(self):
        deck_format = self.format.strip().lower()
        if deck_format not in {"commander"}:
            raise ValueError("Unsupported deck format")
        if deck_format == "commander" and len(self.commanders) < 1:
            raise ValueError("At least one commander is required")
        return self


class BackupCatalogSyncRequest(BaseModel):
    setCodes: list[str] = Field(default_factory=list)


class ProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    color: str | None = Field(default=None, max_length=16)
    avatar: str | None = Field(default=None, max_length=4)
    copyFrom: str | None = Field(default=None, pattern="^[0-9a-f]{32}$")
    copyParts: list[str] | None = None

    @model_validator(mode="after")
    def validate_copy_parts(self):
        if self.copyParts is None:
            return self
        allowed = {"collection", "decks", "storage"}
        if not self.copyFrom:
            raise ValueError("Choose a profile to copy from")
        if not self.copyParts or any(part not in allowed for part in self.copyParts):
            raise ValueError("Choose collection, decks, or storage to copy")
        return self


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    color: str | None = Field(default=None, max_length=16)
    avatar: str | None = Field(default=None, max_length=4)
    isDefault: bool | None = None


class ProfileReorder(BaseModel):
    profileIds: list[str] = Field(default_factory=list)


class BuilderCommanderPrint(BaseModel):
    setCode: str = Field(min_length=1, max_length=16)
    collectorNumber: str = Field(min_length=1, max_length=32)
    finish: int | None = Field(default=None, ge=0, le=2)
    foil: int | None = Field(default=None, ge=0, le=2)

    @model_validator(mode="before")
    @classmethod
    def resolve_finish(cls, values):
        if isinstance(values, dict):
            return _resolve_finish_field(values)
        return values


class BuilderPoolPreview(BaseModel):
    locationSlugs: list[str] = Field(default_factory=list)
    includeDeckStorage: bool = False


class BuilderGenerateRequest(BaseModel):
    commanders: list[BuilderCommanderPrint] = Field(min_length=1, max_length=4)
    locationSlugs: list[str] = Field(default_factory=list)
    includeDeckStorage: bool = False
    landCount: int = Field(default=38, ge=20, le=45)
    budgetCap: float | None = Field(default=None, ge=0)
    excludeCategories: list[str] = Field(default_factory=list)
    slotCounts: dict[str, int] | None = None
    preset: str | None = None


class BuilderImproveRequest(BaseModel):
    deckId: str = Field(min_length=1)
    locationSlugs: list[str] = Field(default_factory=list)
    includeDeckStorage: bool = False
    landCount: int = Field(default=38, ge=20, le=45)
    budgetCap: float | None = Field(default=None, ge=0)
    excludeCategories: list[str] = Field(default_factory=list)
    slotCounts: dict[str, int] | None = None
    preset: str | None = None
    rebuild: bool = False


class DeckBulkCardItem(BaseModel):
    setCode: str = Field(min_length=0, max_length=16)
    collectorNumber: str = Field(min_length=0, max_length=32)
    finish: int | None = Field(default=None, ge=0, le=2)
    foil: int | None = Field(default=None, ge=0, le=2)
    section: str = Field(default="main", min_length=1, max_length=16)
    qty: int = Field(default=1, ge=1, le=99)
    owned: bool | None = None
    cardName: str | None = Field(default=None, max_length=200)

    @model_validator(mode="before")
    @classmethod
    def resolve_finish_optional(cls, values):
        if not isinstance(values, dict):
            return values
        if values.get("finish") is None and values.get("foil") is not None:
            values["finish"] = values["foil"]
        return values


class DeckApplyProposal(BaseModel):
    cards: list[DeckBulkCardItem] = Field(min_length=1)
    mode: str = Field(default="improve", pattern="^(improve|rebuild)$")


class DeckBulkCardsAdd(BaseModel):
    cards: list[DeckBulkCardItem] = Field(min_length=1)
    replaceMain: bool = False


class DeckCsvImport(BaseModel):
    csv: str = Field(default="")
    mode: str = Field(default="merge", pattern="^(merge|set|replace)$")
    section: str = Field(default="main", min_length=1, max_length=16)

    @model_validator(mode="after")
    def validate_csv(self):
        if self.mode != "replace" and not str(self.csv or "").strip():
            raise ValueError("CSV is required unless using replace mode")
        return self


class SaleListingCreate(BaseModel):
    instanceId: int = Field(ge=1)
    listingPrice: float = Field(ge=0)
    notes: str = Field(default="", max_length=500)


class SaleListingListedUpdate(BaseModel):
    listingPrice: float | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=500)
    sortOrder: int | None = None


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)

    @field_validator("content")
    @classmethod
    def strip_content(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("message is empty")
        return text


class ChatMessageRequest(BaseModel):
    messages: list[ChatTurn] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def last_message_is_user(self):
        if self.messages[-1].role != "user":
            raise ValueError("the last message must be from the user")
        return self


class ChatStatus(BaseModel):
    configured: bool
    model: str | None = None
    configPath: str
    error: str | None = None


class ChatReply(BaseModel):
    reply: str


class SaleListingSell(BaseModel):
    salePrice: float = Field(ge=0)


class SaleListingSoldUpdate(BaseModel):
    salePrice: float | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=500)
