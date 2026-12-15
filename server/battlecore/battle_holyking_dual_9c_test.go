package battlecore

import (
	"fmt"
	"os"
	"path/filepath"
	"slices"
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
				checkDual9CSingerSupport(t, catalog, id)
				checkSingerCAfterPalomides(t, catalog, id)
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

func checkSingerCAfterPalomides(t *testing.T, catalog *CombatCatalog, id int) {
	t.Helper()
	e, palomides := finalEngine(catalog, 9, 10219020, 99)
	e.players[0].Deck[1] = BattleCard{CardID: id, CardType: 2, Level: 80}
	skill, _, err := catalog.CardSkill(id, 4)
	if err != nil {
		t.Fatal(err)
	}
	singer := battleAction{memberType: 1, cardID: id, cardType: 2, cardLevel: 80, skill: skill}
	e.turnActions = []battleAction{palomides, singer}
	chains := battleActionChainCounts(e.turnActions)
	if _, err := e.executePlayerAction(palomides, chains); err != nil {
		t.Fatal(err)
	}
	rows, err := e.executePlayerAction(singer, chains)
	if err != nil {
		t.Fatal(err)
	}
	if len(rows) == 0 || rows[0].Command != CommandCardSkill || rows[0].Args[8] != int64(skill.FunctionID) || rows[0].Args[9] != 0 {
		t.Fatalf("expected the unconditional Singer C skill, got %+v", rows)
	}
	// Each target needs all five result slots in the order consumed by the heal sequence.
	for _, player := range e.players {
		var commands []int
		for _, row := range rows {
			switch row.Command {
			case 61, CommandBuff, 207:
				if row.Args[0] == int64(player.MemberType) {
					finalEqual(t, "effect slot", int(row.Args[1]), len(commands))
					commands = append(commands, row.Command)
				}
			}
		}
		if !slices.Equal(commands, []int{61, CommandBuff, CommandBuff, CommandBuff, 207}) {
			t.Fatalf("member %d heal/buff/burst sequence: %v", player.MemberType, commands)
		}
		for _, param := range []string{"ATK", "INT"} {
			buff := mod2Effect(t, player.Effects, "ATK_UP_BY_SELF_PARAM", param)
			finalEqual(t, "full-level support after heal", buff.Value, 30000+e.players[0].HP/2)
			finalEqual(t, "support duration", buff.Remaining, 3)
		}
		finalEqual(t, "combined sword gain", player.Burst, 30+50)
	}
}

func checkDual9CSingerSupport(t *testing.T, catalog *CombatCatalog, singerID int) {
	t.Helper()
	engine := newSphereContractEngine(catalog)
	merc, singer := &engine.players[0], &engine.players[3]
	element := singerID - 99873076
	singer.Deck[0] = BattleCard{CardID: singerID, CardType: 1, Level: 80}
	singer.BaseMaxHP, singer.MaxHP, singer.HP = 999999, 999999, 999999
	if _, err := engine.executeMainCardPassives(singer); err != nil {
		t.Fatal(err)
	}
	merc.BaseAttack, merc.Attack, merc.LimitAttack = 467780, 467780, 999999
	merc.BaseMagic, merc.Magic, merc.LimitMagic = 484850, 484850, 999999
	merc.Deck[0], merc.Hand[0] = BattleCard{CardID: 99873031 + element, CardType: 1, Level: 80}, 1
	const capped = 450000 + 20*999999
	// Three retained blessings, physical then two magical, all capped last turn.
	for index, id := range []int{99873031 + element, 99873021 + element, 99873021 + element} {
		call := catalog.Skills[catalog.Cards[id].CallSkillID][0]
		merc.BlessHolds = append(merc.BlessHolds, battleBlessHold{
			SourceMember: 1, Target: 1, CardType: 22, AppendIndex: index, CardLevel: 80,
			Skill: call, Roles: catalog.SkillRoles[call.FunctionID], Remaining: 3, Repeat: true,
			Power: capped, PowerKnown: true,
		})
	}
	skill := catalog.Skills[catalog.Cards[singerID].ArthurSkillID][0]
	support := battleAction{memberType: 4, cardID: singerID, cardType: 1, cardLevel: 80, skill: skill}
	engine.turnActions = []battleAction{support}
	engine.selectedPlays = map[int]cardPlaySubmission{1: {}, 4: {CardTypes: [5]int{1}}}
	rows, err := engine.selectionCardDisplayResults(1, 1)
	if err != nil {
		t.Fatal(err)
	}
	finalEqual(t, "hand and blessing previews", len(rows), 4)
	for index, power := range []int64{9805600, 9805600, 10147000, 10147000} {
		if rows[index].Command != CommandCardUpdate || rows[index].Args[7] != power {
			t.Fatalf("pre-support preview %d: %+v", index, rows[index])
		}
	}
	rows, err = engine.executePlayerAction(support, map[string]int{skill.Attribute: 1})
	if err != nil {
		t.Fatal(err)
	}
	finalEqual(t, "supported attack", merc.Attack, 999999)
	finalEqual(t, "supported magic", merc.Magic, 999999)
	var updates [4]bool
	for _, row := range rows {
		if row.Command != CommandCardUpdate2 || row.Args[0] != 1 || row.Args[2] != capped {
			continue
		}
		if row.Args[1] == 1 {
			updates[0] = true
		} else if row.Args[1] == 22 {
			updates[1+row.Args[4]] = true
		}
	}
	if updates != [4]bool{true, true, true, true} {
		t.Fatalf("missing hand or blessing power updates after support: %v", updates)
	}

	// Use the actual seven-hit CALLs against a neutral target without armor.
	// A critical changes damage, never the base power published on the card.
	engine.enemies[0].Defense, engine.enemies[0].MDefense = 0, 0
	engine.turnActions = []battleAction{{memberType: 1, cardType: 1}, {memberType: 1, cardType: 2}}
	rows, err = engine.executeBlessHolds("ENEMY_ACTION_END", 22)
	if err != nil {
		t.Fatal(err)
	}
	const damage = capped * 108 / 100 // Singer's matching passive adds 8%.
	normal, critical := 0, 0
	for _, row := range rows {
		if row.Command != 60 || row.Args[0] != 5 || row.Args[8] != 0 {
			continue
		}
		switch {
		case row.Args[7] == 1 && -row.Args[2] == 3*damage:
			critical++
		case row.Args[7] == 0 && -row.Args[2] == damage:
			normal++
		default:
			t.Fatalf("unexpected supported hit: %+v", row)
		}
	}
	if normal+critical != 21 || normal == 0 || critical == 0 {
		t.Fatalf("expected both normal and critical blessing hits, got %d and %d", normal, critical)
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
