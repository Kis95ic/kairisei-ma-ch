package masterdata

import (
	"encoding/json"
	"os"
	"path/filepath"
	"reflect"
	"slices"
	"testing"

	"kairisei.local/server/internal/gamestate"
)

func TestSanqianRuntimeIdentity(t *testing.T) {
	root := os.Getenv("CN602_SANQIAN_SET")
	if root == "" {
		t.Skip("set CN602_SANQIAN_SET to generated Holy King masters")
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
	cards := map[int]gamestate.Card{}
	for _, card := range master.CardTemplates {
		cards[card.CardID] = card
	}
	var group []int
	for _, g := range master.CardGroupProfiles {
		if g.GroupID == 20020014 {
			group = g.MemberCardIDs
		}
	}
	for id := 99873001; id <= 99873020; id++ {
		card, ok := cards[id]
		job, element := (id-99873001)/5, (id-99873001)%5
		if !ok || card.Name != "圣王型 三千灵变" || card.LevelMax != 80 || card.RarityRank != 7 || card.SameCardID != 99873001 || card.SameSupportCardID != 99873001+job*5 || card.FusionAttributes != 1<<element {
			t.Fatalf("invalid new template: %+v", card)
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
				t.Fatalf("%d level %d: %+v != %+v", id, level, got, want)
			}
		}
		if !slices.Contains(group, id) {
			t.Fatalf("missing Holy King group member %d", id)
		}
		if master.CardSellExtract.BaseCardIDs[id] != 99873001 || master.CardSellExtract.BaseRarities[99873001] != 7 {
			t.Fatalf("missing sale mapping %d", id)
		}
		if _, ok := master.DeckRankPolicy.Cards[id]; !ok {
			t.Fatalf("missing rank rule %d", id)
		}
	}
	pages := master.CardCollectionPages
	if !reflect.DeepEqual(pages[len(pages)-2], []int{99873001, 99873002, 99873003, 99873004, 99873005, 99873006, 99873007, 99873008, 99873009, 99873010}) ||
		!reflect.DeepEqual(pages[len(pages)-1], []int{99873011, 99873012, 99873013, 99873014, 99873015, 99873016, 99873017, 99873018, 99873019, 99873020}) {
		t.Fatal("new collection pages missing")
	}
}
