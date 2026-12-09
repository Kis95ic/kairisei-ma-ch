package masterdata

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"

	"kairisei.local/server/internal/gamestate"
)

func TestHolyKingDual9CRuntimeIdentity(t *testing.T) {
	root := os.Getenv("CN602_DUAL_9C_SET")
	if root == "" {
		t.Skip("set CN602_DUAL_9C_SET to the generated dual-attribute masters")
	}
	raw, err := os.ReadFile(filepath.Join(root, "resource-set.json"))
	if err != nil {
		t.Fatal(err)
	}
	var manifest struct {
		Entrypoints map[string]string `json:"entrypoints"`
	}
	if err = json.Unmarshal(raw, &manifest); err != nil {
		t.Fatal(err)
	}
	master, err := LoadCardRuntimeMaster(filepath.Join(root, manifest.Entrypoints["cn-card-master"]))
	if err != nil {
		t.Fatal(err)
	}
	cards := make(map[int]gamestate.Card, len(master.CardTemplates))
	for _, card := range master.CardTemplates {
		cards[card.CardID] = card
	}
	var holyGroup []int
	for _, group := range master.CardGroupProfiles {
		if group.GroupID == 20020014 {
			holyGroup = group.MemberCardIDs
		}
	}
	for index := 0; index < 60; index++ {
		id, job, combo := 99873021+index, index/15, index%15
		card, ok := cards[id]
		if !ok || card.Name == "" || card.LevelMax != 80 || card.RarityRank != 7 ||
			card.SameCardID != 99873021+combo || card.SameSupportCardID != 99873021+job*15 {
			t.Fatalf("invalid dual-attribute template %d: %+v", id, card)
		}
		if card.FusionAttributes == 0 || len(card.SkillLevels) != 1 || card.SkillLevels[0] != 1 {
			t.Fatalf("invalid dual-attribute identity %d: %+v", id, card)
		}
		if !containsCardID(holyGroup, id) {
			t.Fatalf("missing Holy King group member %d", id)
		}
		if _, ok := master.DeckRankPolicy.Cards[id]; !ok {
			t.Fatalf("missing deck-rank policy for %d", id)
		}
		if master.CardSellExtract.BaseCardIDs[id] != 99873021+combo {
			t.Fatalf("missing sell-extract mapping for %d", id)
		}
		for _, level := range []int{1, 80} {
			got, err := master.CardProgressionPolicy.ParametersAt(card, level, 0, 0)
			if err != nil {
				t.Fatal(err)
			}
			want := gamestate.CardParameter{HP: 8640, Attack: 2880, Magic: 2880, Mind: 1440}
			if level == 80 {
				want = gamestate.CardParameter{HP: 12000, Attack: 4000, Magic: 4000, Mind: 2000}
			}
			if got != want {
				t.Fatalf("card %d level %d parameters %+v, want %+v", id, level, got, want)
			}
		}
	}
	if len(master.CardCollectionPages) < 6 ||
		len(master.CardCollectionPages[len(master.CardCollectionPages)-1]) != 10 {
		t.Fatal("dual-attribute cards were not appended to valid collection pages")
	}
}

func containsCardID(cards []int, wanted int) bool {
	for _, id := range cards {
		if id == wanted {
			return true
		}
	}
	return false
}
