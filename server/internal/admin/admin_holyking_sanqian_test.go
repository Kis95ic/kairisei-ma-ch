package admin

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"

	"kairisei.local/server/internal/masterdata"
	"kairisei.local/server/internal/multiplayer"
)

func TestSanqianAdminGrantCatalog(t *testing.T) {
	root, asset := os.Getenv("CN602_SANQIAN_SET"), os.Getenv("CN602_SANQIAN_ASSET_MAP")
	if root == "" || asset == "" {
		t.Skip("set CN602_SANQIAN_SET and CN602_SANQIAN_ASSET_MAP")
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
	path := filepath.Join(root, manifest.Entrypoints["cn-card-master"])
	master, err := masterdata.LoadCardRuntimeMaster(path)
	if err != nil {
		t.Fatal(err)
	}
	resources, err := loadAdminCardResources(master, path, asset)
	if err != nil {
		t.Fatal(err)
	}
	_, catalog, err := BuildAdminCatalog(master, masterdata.ItemRuntimeMaster{})
	if err != nil {
		t.Fatal(err)
	}
	base := filepath.Join(root, "_local/control/server")
	details, err := multiplayer.LoadOperationsCardCatalog(filepath.Join(base, "cn602-card-master/card.csv"), filepath.Join(base, "cn602-battle-master"))
	if err != nil {
		t.Fatal(err)
	}
	for id := 99873001; id <= 99873020; id++ {
		r := resources[id]
		if !r.Ready || r.PictID != 99973002 || r.Name != "圣王型 三千灵变" {
			t.Fatalf("unavailable new card: %d %+v", id, r)
		}
		card, ok := catalog[adminCatalogKey(6, id)]
		if !ok || card.GachaEligible || int(card.ArthurType) != (id-99873001)/5+1 || card.LevelMax != 80 {
			t.Fatalf("wrong admin card: %+v", card)
		}
		if got, want := details[id].Cost, []int{9, 7, 9, 5}[(id-99873001)/5]; got != want {
			t.Fatalf("card %d catalog cost %d, want %d", id, got, want)
		}
	}
}
