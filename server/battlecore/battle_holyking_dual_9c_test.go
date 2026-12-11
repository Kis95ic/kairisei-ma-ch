package battlecore

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestHolyKingDual9C(t *testing.T) {
	root := os.Getenv("CN602_DUAL_9C_SET")
	if root == "" {
		t.Skip("set CN602_DUAL_9C_SET to the generated dual-attribute masters")
	}
	base := filepath.Join(root, "_local/control/server")
	catalog, err := LoadCombatCatalog(filepath.Join(base, "cn602-card-master/card.csv"), filepath.Join(base, "cn602-battle-master"))
	if err != nil {
		t.Fatal(err)
	}
	if err := catalog.ValidatePlayerFunctionCoverage(); err != nil {
		t.Fatal(err)
	}
	for index := 0; index < 60; index++ {
		job, variant := index/15, index%15/5
		id := 99873021 + index
		t.Run(fmt.Sprint(id), func(t *testing.T) {
			card := catalog.Cards[id]
			if err := catalog.ValidateMainCardPassives(card); err != nil {
				t.Fatal(err)
			}
			attributes := strings.Split(catalog.Skills[card.ArthurSkillID][0].Attribute, "_")
			if len(attributes) != 2 {
				t.Fatalf("expected two ordered attributes, got %v", attributes)
			}
			rates := [3]string{"140", "180", "270"}
			for tier, loveRate := range [3]int{25, 50, 100} {
				support, roles, err := catalog.CardSupportSkill(BattleCard{
					CardID: id, Level: 80, LoveRate: loveRate, HasLoveRate: true,
				})
				if err != nil || support.ID != card.SupportSkillIDs[tier+1] || len(roles) != 1 {
					t.Fatalf("support tier %d: skill=%+v roles=%+v err=%v", tier, support, roles, err)
				}
				role := roles[0]
				if role.Function != "DAMAGE_BOOST" || role.Target != "SELECT" ||
					role.Parameters[1] != rates[tier] || role.Parameters[5] != strings.Join(attributes, "_") ||
					role.Parameters[6] != "ALL" {
					t.Fatalf("support tier %d does not match the Millionaire damage EX: %+v", tier, role)
				}
			}
			wantCost := 9
			if job != 0 && variant == 2 {
				wantCost = 5
			}
			for arthur := 1; arthur <= 4; arthur++ {
				skill, _, err := catalog.CardSkill(id, arthur)
				if err != nil || skill.Cost != wantCost || skill.Attribute != strings.Join(attributes, "_") {
					t.Fatalf("job %d card cost and attributes: %+v %v", arthur, skill, err)
				}
			}

			e, action := finalEngine(catalog, job*3, id, 40)
			for i := range e.enemies[:e.enemyCount] {
				e.enemies[i].Trance.State = 1
			}
			hits := func(rows []BattleResult) [2]int {
				var count [2]int
				for _, row := range rows {
					if row.Command == 60 && row.Args[2] < 0 && row.Args[8] == 0 {
						count[row.Args[0]-5]++
					}
				}
				return count
			}
			rows, err := e.executePlayerAction(action, map[string]int{action.skill.Attribute: 1})
			if err != nil {
				t.Fatal(err)
			}
			wantHits := [][2]int{{7, 7}, {7, 0}, {0, 0}}[variant]
			if job == 0 && variant == 2 {
				wantHits = [2]int{7, 0}
			}
			if got := hits(rows); got != wantHits {
				t.Fatalf("awakened skill hits %v, want %v", got, wantHits)
			}
			if job == 1 {
				for _, player := range e.players {
					finalEqual(t, "extra draw", mod2Effect(t, player.Effects, "DEAL_BONUS", "").Value, 4)
					finalEqual(t, "immediate sword gain", player.Burst, 30*boolInt(variant == 2))
					finalEqual(t, "initial attack limit", player.LimitAttack, 99999)
					finalEqual(t, "initial magic limit", player.LimitMagic, 99999)
					if variant != 1 {
						for _, parameter := range []string{"DEF", "MDEF"} {
							buff := mod2Effect(t, player.Effects, "DEF_UP_BY_SELF_PARAM", parameter)
							finalEqual(t, "level 40 defense plus 50% current HP", buff.Value, 20000)
							finalEqual(t, "defense duration", buff.Remaining, 3)
						}
					}
				}
			}
			if job == 3 && variant == 2 {
				finalEqual(t, "CALL reference", card.CallSkillID, 0)
				finalEqual(t, "registered blessing", len(e.players[0].BlessHolds), 0)
				for _, player := range e.players {
					finalEqual(t, "healed HP", player.HP, 100000)
					for _, parameter := range []string{"ATK", "INT"} {
						support := mod2Effect(t, player.Effects, "ATK_UP_BY_SELF_PARAM", parameter)
						finalEqual(t, "level 40 support plus 50% of healed HP", support.Value, 65000)
					}
					critical := mod2Effect(t, player.Effects, "CRITICAL_DAMAGE_BOOST", "")
					finalEqual(t, "critical damage above 150%", critical.Value, 150)
					finalEqual(t, "critical duration", critical.Remaining, 2)
					finalEqual(t, "immediate sword gain", player.Burst, 50)
				}
			} else {
				finalEqual(t, "registered blessing", len(e.players[0].BlessHolds), 1)
				finalEqual(t, "duration", e.players[0].BlessHolds[0].Remaining, 4)
				e.turnActions = append(e.turnActions,
					battleAction{memberType: 1, sphereSlot: 1, skill: action.skill},
					battleAction{memberType: 2, cardType: 2, skill: action.skill})
				rows, err = e.executeBlessHolds("ENEMY_ACTION_END", 22)
				if err != nil {
					t.Fatal(err)
				}
				finalEqual(t, "other player and Sphere excluded", finalHoldCount(rows), 0)
				e.turnActions = append(e.turnActions, battleAction{memberType: 1, cardType: 2})
				e.turn++
				e.tickBlessHolds()
				finalEqual(t, "missed trigger consumed a turn", e.players[0].BlessHolds[0].Remaining, 3)
				e.enemies[1].Trance.State = 2
				gauge := e.players[0].Burst
				rows, err = e.executeBlessHolds("ENEMY_ACTION_END", 22)
				if err != nil {
					t.Fatal(err)
				}
				finalEqual(t, "two own cards trigger once", finalHoldCount(rows), 1)
				if got := hits(rows); got != [2]int{7, 7} {
					t.Fatalf("blessing hits %v, want [7 7]", got)
				}
				finalEqual(t, "ordinary enemy gauge", e.enemies[0].Trance.Value, 800)
				finalEqual(t, "heated enemy gauge", e.enemies[1].Trance.Value, 600)
				finalEqual(t, "blessing sword gain", e.players[0].Burst-gauge, 30)
				if job == 1 {
					for _, player := range e.players {
						switch variant {
						case 1:
							for _, parameter := range []string{"DEF", "MDEF"} {
								buff := mod2Effect(t, player.Effects, "DEF_UP_BY_SELF_PARAM", parameter)
								finalEqual(t, "level 40 blessing defense plus 50% current HP", buff.Value, 20000)
								finalEqual(t, "blessing defense duration", buff.Remaining, 3)
							}
						case 2:
							finalEqual(t, "blessing attack limit", player.LimitAttack, 149999)
							finalEqual(t, "blessing magic limit", player.LimitMagic, 149999)
						}
					}
				}
				for range 3 {
					e.turn++
					e.tickBlessHolds()
				}
				finalEqual(t, "blessing expired after four turns", len(e.players[0].BlessHolds), 0)
			}
			if job == 0 && variant == 2 || job == 2 && variant > 0 || job == 3 && variant == 1 {
				checkDual9CSelectedWeakness(t, catalog, job, variant, id)
			}

			for _, slot := range []int{1, 2} {
				e, action := finalEngine(catalog, job*3, id, 1)
				owner := &e.players[0]
				owner.Deck[0], owner.Deck[slot-1] = owner.Deck[slot-1], owner.Deck[0]
				owner.Deck[0].CardType, owner.Deck[slot-1].CardType = 1, slot
				if _, err := e.executeMainCardPassives(owner); err != nil {
					t.Fatal(err)
				}
				for _, player := range e.players {
					finalEqual(t, "fixed physical limit", player.LimitAttack, 149999)
					finalEqual(t, "fixed magical limit", player.LimitMagic, 149999)
					for _, attr := range append(attributes, action.skill.Attribute) {
						_, rate := damageBoostTerms(player.Effects, attr, "MAGIC", 9)
						finalEqual(t, "either attribute applies once", rate, 80)
					}
					if job == 0 {
						boost := mod2Effect(t, player.Effects, "ATTR_DEF_DOWN_BOOST", "")
						finalEqual(t, "resistance reduction reinforcement", boost.Rate, 500)
					}
				}
				finalEqual(t, "independent passive cost", e.effectiveCardCost(owner, slot, 9), 9)
			}
		})
	}
}

func checkDual9CSelectedWeakness(t *testing.T, catalog *CombatCatalog, job, variant, id int) {
	t.Helper()
	for _, matchup := range [][3]string{{"FIRE", "ICE", "FREEZE"}, {"ICE", "WIND", "BLEED"},
		{"WIND", "FIRE", "BURN"}, {"LIGHT", "DARK", "POISON"}, {"DARK", "LIGHT", "ELECTRIC"},
		{"FIRE_DARK", "LIGHT", "ELECTRIC"}} {
		t.Run(matchup[0], func(t *testing.T) {
			e, action := finalEngine(catalog, job*3, id, 80)
			action.target = 6
			e.enemies[0].Attribute = "WIND"
			e.enemies[1].Attribute = matchup[0]
			if _, err := e.executePlayerAction(action, map[string]int{action.skill.Attribute: 1}); err != nil {
				t.Fatal(err)
			}
			for _, enemy := range e.enemies[:e.enemyCount] {
				if job == 2 {
					dot := mod2Effect(t, enemy.Effects, matchup[2], "")
					finalEqual(t, "ailment duration", dot.Remaining, 3)
					finalEqual(t, "ailment base power", dot.Parameters[1], 30000)
					finalEqual(t, "ailment percent", dot.Parameters[2], 1600)
				} else {
					down := mod2Effect(t, enemy.Effects, "ATTR_DEF_DOWN", "")
					if down.Attribute != matchup[1] || down.Value != 1200000 || down.Remaining != 3 {
						t.Fatalf("enemy %d resistance effect: %+v", enemy.MemberType, down)
					}
				}
			}
			if job == 2 && variant == 2 {
				if hasActiveCombatEffect(e.enemies[0].Effects, "WEAKNESS") {
					t.Fatal("mark reached the unselected enemy")
				}
				mark := mod2Effect(t, e.enemies[1].Effects, "WEAKNESS", "")
				finalEqual(t, "mark rate", mark.Rate, 1200)
				finalEqual(t, "mark duration", mark.Remaining, 3)
				for _, enemy := range e.enemies[:e.enemyCount] {
					finalEqual(t, "physical attack after reduction", enemy.Attack, 65000)
					finalEqual(t, "magical attack after reduction", enemy.Magic, 65000)
				}
				finalEqual(t, "removed immediate sword gain", e.players[0].Burst, 0)
			}
			if job != 2 {
				for _, player := range e.players {
					enchant := mod2Effect(t, player.Effects, "ENCHANT", "")
					if enchant.Attribute != matchup[1] || enchant.Value != 1200000 || enchant.Remaining != 3 {
						t.Fatalf("player %d enchant: %+v", player.MemberType, enchant)
					}
				}
			}
		})
	}
}
