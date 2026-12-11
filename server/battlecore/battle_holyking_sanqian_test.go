package battlecore

import (
	"fmt"
	"os"
	"path/filepath"
	"testing"
)

func sanqianCatalog(t *testing.T) *CombatCatalog {
	t.Helper()
	root := os.Getenv("CN602_SANQIAN_SET")
	if root == "" {
		t.Skip("set CN602_SANQIAN_SET to the generated Holy King masters")
	}
	base := filepath.Join(root, "_local/control/server")
	catalog, err := LoadCombatCatalog(filepath.Join(base, "cn602-card-master/card.csv"), filepath.Join(base, "cn602-battle-master"))
	if err != nil {
		t.Fatal(err)
	}
	if err = catalog.ValidatePlayerFunctionCoverage(); err != nil {
		t.Fatal(err)
	}
	return catalog
}

func TestSanqianPassiveHPAndLeaderCost(t *testing.T) {
	catalog := sanqianCatalog(t)
	for job := 0; job < 4; job++ {
		for element := 0; element < 5; element++ {
			for _, level := range []int{1, 40, 80} {
				for _, slot := range []int{1, 2, 10} {
					id := 99873001 + job*5 + element
					t.Run(fmt.Sprintf("%d/L%d/slot%d", id, level, slot), func(t *testing.T) {
						e, a := finalEngine(catalog, job*3, id, level)
						owner := &e.players[0]
						owner.Deck[0], owner.Deck[slot-1] = owner.Deck[slot-1], owner.Deck[0]
						owner.Deck[0].CardType, owner.Deck[slot-1].CardType = 1, slot
						if err := catalog.ValidateMainCardPassives(catalog.Cards[id]); err != nil {
							t.Fatal(err)
						}
						rows, err := e.executeMainCardPassives(owner)
						if err != nil {
							t.Fatal(err)
						}
						if _, err = encodeOptionalBattleResults(rows); err != nil {
							t.Fatal(err)
						}
						for i := range e.players {
							p := &e.players[i]
							for _, effect := range p.Effects {
								if effect.Function == "BEGINNING_DRAW" {
									t.Fatal("new passive must not guarantee initial draw")
								}
							}
							finalEqual(t, "party fixed HP", p.MaxHP, 112000)
							finalEqual(t, "native HP increment once", p.HP, 22000)
							hp := mod2Effect(t, p.Effects, "ATK_UP_FIXED", "MAX_HP")
							finalEqual(t, "persistent HP list", hp.ListType, 1)
							finalEqual(t, "HP delta", hp.Delta, 12000)
							for _, kind := range []string{"PHYSICS", "MAGIC"} {
								_, rate := damageBoostTerms(p.Effects, a.skill.Attribute, kind, 9)
								finalEqual(t, "team elemental damage", rate, 150)
								_, unrelated := damageBoostTerms(p.Effects, "NEUTRAL", kind, 9)
								finalEqual(t, "unrelated attribute", unrelated, 0)
							}
							before := p.MaxHP
							for turn := 0; turn < 105; turn++ {
								e.turn++
								e.tickMemberPersistentEffects(nil, p)
							}
							finalEqual(t, "permanent HP neither repeats nor expires", p.MaxHP, before)
							finalEqual(t, "no passive gauge", p.Burst, 0)
							finalEqual(t, "effects count", len(p.Effects), 2+3*boolInt(i == 0 && slot == 1))
						}
						cost := []int{9, 5, 9, 5}[job]
						skill, _, err := e.handCardSkill(owner, owner.Deck[slot-1])
						if err != nil {
							t.Fatal(err)
						}
						finalEqual(t, "actual skill base cost", skill.Cost, cost)
						finalEqual(t, "own card cost", e.effectiveCardCost(owner, slot, skill.Cost), cost-3*boolInt(slot == 1))
						costRow := e.playerCardCostResult(owner, slot, skill.Cost)
						finalEqual(t, "hand cost wire", int(costRow.Args[2]), cost-3*boolInt(slot == 1))
						// Use a different slot so the native original-cost filter sees this fixture.
						fakeSlot := 9
						for _, tags := range [][8]int{{}, {20020014}, {20020006}, {20020014, 20020006}} {
							for _, original := range []int{0, 1, 4, 5, 7, 9} {
								fake := catalog.Cards[owner.Deck[fakeSlot-1].CardID]
								fake.ProfileTags = tags
								catalog.Cards[fake.ID] = fake
								catalog.Skills[fake.NormalSkillID][0].Cost = original
								discount := 0
								if slot == 1 {
									discount = boolInt(tags[0] != 0) + boolInt(tags[1] != 0) + 2*boolInt(original >= 5)
								}
								finalEqual(t, "series and threshold cost", e.effectiveCardCost(owner, fakeSlot, original), max(0, original-discount))
								e.players[1].Deck[fakeSlot-1] = owner.Deck[fakeSlot-1]
								finalEqual(t, "cost remains owner-only", e.effectiveCardCost(&e.players[1], fakeSlot, original), original)
							}
						}
					})
				}
			}
		}
	}
}

func TestSanqianNormalAndAwakenedCosts(t *testing.T) {
	catalog := sanqianCatalog(t)
	for id := 99873001; id <= 99873020; id++ {
		card := catalog.Cards[id]
		want := []int{9, 5, 9, 5}[(id-99873001)/5]
		finalEqual(t, "card detail cost uses normal skill", catalog.Skills[card.NormalSkillID][0].Cost, want)
		for arthurType := 1; arthurType <= 4; arthurType++ {
			skill, _, err := catalog.CardSkill(id, arthurType)
			if err != nil {
				t.Fatal(err)
			}
			finalEqual(t, "matching or other job base cost", skill.Cost, want)
		}
		for _, branch := range catalog.Skills[card.ArthurSkillID] {
			finalEqual(t, "all awakened branch costs", branch.Cost, want)
		}
	}
}

func TestSanqianHPStacksWithExistingPassive(t *testing.T) {
	catalog := sanqianCatalog(t)
	for _, id := range []int{99873001, 99873006, 99873011, 99873016} {
		job := (id - 99873001) / 5
		e, _ := finalEngine(catalog, job*3, id, 80)
		if _, err := e.executeMainCardPassives(&e.players[0]); err != nil {
			t.Fatal(err)
		}
		// Pellias grants the same fixed party HP bonus.
		e.players[1].ArthurType = 4
		e.players[1].Deck[0] = BattleCard{CardID: 11001220, CardType: 1, Level: 99}
		if _, err := e.executeMainCardPassives(&e.players[1]); err != nil {
			t.Fatal(err)
		}
		for i := range e.players {
			finalEqual(t, "two independent valid HP sources", e.players[i].MaxHP, 124000)
		}
	}
}

func TestSanqianActiveBranchesAndEffects(t *testing.T) {
	catalog := sanqianCatalog(t)
	for job := 0; job < 4; job++ {
		for element := 0; element < 5; element++ {
			id := 99873001 + job*5 + element
			for _, level := range []int{1, 40, 80} {
				for mask := 0; mask < 4; mask++ {
					t.Run(fmt.Sprintf("%d/L%d/gates%d", id, level, mask), func(t *testing.T) {
						e, a := finalEngine(catalog, job*3, id, level)
						for i := 0; i < e.enemyCount; i++ {
							e.enemies[i].Trance.State = 1
						}
						if mask&1 != 0 {
							e.turnActions = append(e.turnActions, battleAction{memberType: 1, cardType: 2, skill: CombatSkillDefinition{Attribute: a.skill.Attribute}})
						}
						// Neither another player's matching card nor a Sphere satisfies the own-card condition.
						e.turnActions = append(e.turnActions, battleAction{memberType: 2, cardType: 2, skill: a.skill}, battleAction{memberType: 1, sphereSlot: 1, skill: a.skill}, battleAction{memberType: 1, cardType: 3, skill: CombatSkillDefinition{Attribute: "NEUTRAL"}})
						chain := 1 + 3*boolInt(mask&2 != 0)
						strong := mask == 3
						selected, index := e.selectCombatSkillBranchWithIndex(a, e.turnActions, map[string]int{a.skill.Attribute: chain})
						finalEqual(t, "AND branch", index, boolInt(strong))
						roles := catalog.SkillRoles[selected.FunctionID]
						wantSlots := 4 + boolInt(strong)
						if job == 3 {
							wantSlots = 3 + 2*boolInt(strong)
						}
						finalEqual(t, "active slots", len(roles), wantSlots)
						rows, err := e.executePlayerAction(a, map[string]int{a.skill.Attribute: chain})
						if err != nil {
							t.Fatal(err)
						}
						if _, err = encodeOptionalBattleResults(rows); err != nil {
							t.Fatal(err)
						}
						gauge := []int{50, 0, 50, 0}[job]
						for _, p := range e.players {
							finalEqual(t, "one party gauge increase", p.Burst, gauge)
							if job == 3 {
								cap := 0
								if strong {
									cap = sanqianValue(250000, level)
								}
								finalEqual(t, "ATK limit", p.LimitAttack, 99999+cap)
								finalEqual(t, "INT limit", p.LimitMagic, 99999+cap)
							}
							if job == 1 {
								shield := mod2Effect(t, p.Effects, "ATTACK_BARRIER_APPOINT_ATTR", "")
								finalEqual(t, "shield threshold", shield.Value, sanqianValue(1000000, level))
								finalEqual(t, "shield uses", shield.Uses, 3)
								if shield.Attribute != finalGuards[element] {
									t.Fatal("wrong shield attribute")
								}
								for _, kind := range []string{"PHYSICS", "MAGIC"} {
									boost := countedDamageSnapshot(p.Effects, a.skill.Attribute, kind)
									finalEqual(t, "counted boost", len(boost), 1)
									finalEqual(t, "tenth hit", countedDamageHitRate(boost, 9), 200)
									finalEqual(t, "eleventh hit", countedDamageHitRate(boost, 10), 0)
								}
								finalEqual(t, "extra draw requires both conditions", boolInt(hasActiveCombatEffect(p.Effects, "DEAL_BONUS")), boolInt(strong))
								if strong {
									finalEqual(t, "extra draw", mod2Effect(t, p.Effects, "DEAL_BONUS", "").Value, 4)
								}
							}
							if job == 3 {
								amount := sanqianValue(100000, level) + e.players[0].HP/2
								finalEqual(t, "singer ATK", p.Attack, min(p.LimitAttack, 10000+amount))
								finalEqual(t, "singer INT", p.Magic, min(p.LimitMagic, 10000+amount))
							}
							for _, effect := range p.Effects {
								if effect.Function != "DEAL_BONUS" {
									finalEqual(t, "active duration", effect.Remaining, 3)
								}
							}
						}
						if job == 0 || job == 2 {
							for _, enemy := range e.enemies[:2] {
								finalEqual(t, "resist down", mod2Effect(t, enemy.Effects, "ATTR_DEF_DOWN", "").Value, sanqianValue(1200000, level))
								finalEqual(t, "no attack debuffs", len(enemy.Effects), 1)
							}
						}
						if job == 3 {
							finalEqual(t, "one blessing", len(e.players[0].BlessHolds), 1)
							return
						}
						wantHits := 4 + 3*boolInt(strong)
						if job == 0 {
							wantHits *= e.enemyCount
						}
						if job == 1 {
							wantHits = 7
						}
						hits := 0
						for _, row := range rows {
							if row.Command == 60 && row.Args[2] < 0 {
								if job == 0 {
									if got := int(row.Args[0]); got < 5 || got >= 5+e.enemyCount {
										t.Fatalf("mercenary area attack hit non-enemy member %d", got)
									}
								} else {
									finalEqual(t, "single selected enemy", int(row.Args[0]), 5)
								}
								hits++
							}
						}
						finalEqual(t, "damage hit count", hits, wantHits)
						if job == 0 {
							if e.enemies[0].HP >= 1000000000 || e.enemies[1].HP >= 1000000000 {
								t.Fatal("mercenary area attack must damage every living enemy")
							}
						} else {
							finalEqual(t, "untargeted enemy HP", e.enemies[1].HP, 1000000000)
						}
						if job == 0 || job == 2 {
							for _, p := range e.players {
								finalEqual(t, "ATK cap unchanged", p.LimitAttack, 99999)
								finalEqual(t, "INT cap unchanged", p.LimitMagic, 99999)
								for _, effect := range p.Effects {
									if effect.Function == "ENCHANT" {
										t.Fatal("mercenary granted enchant")
									}
								}
							}
							modifiers := collectAttackModifiers(roles, &e.players[0], level, chain, false)
							finalEqual(t, "opposite stat added once to each attack", modifiers.damageIncrease, 200000*boolInt(strong))
							finalEqual(t, "attack display includes both stats", e.cardDisplayPower(&e.players[0], level, selected, roles), sanqianValue(450000, level)+200000+modifiers.damageIncrease)
						}
					})
				}
			}
		}
	}
}

func TestSanqianBlessingCleansesFourTurns(t *testing.T) {
	catalog := sanqianCatalog(t)
	dots := []string{"BLEED", "BURN", "FREEZE", "POISON", "ELECTRIC"}
	for element, cured := range dots {
		e, a := finalEngine(catalog, 9, 99873016+element, 80)
		if _, err := e.executePlayerAction(a, map[string]int{a.skill.Attribute: 1}); err != nil {
			t.Fatal(err)
		}
		e.turnActions = []battleAction{a, {memberType: 1, cardType: 2, skill: CombatSkillDefinition{Attribute: "NEUTRAL"}}}
		for turn := 0; turn < 4; turn++ {
			hot := turn%2 == 0
			for i := range e.enemies[:e.enemyCount] {
				e.enemies[i].Trance.State = 1 + boolInt(hot)
				e.enemies[i].Trance.Value = 800
			}
			for i := range e.players {
				p := &e.players[i]
				p.Effects = nil
				p.Burst = 0
				for n, fn := range []string{"COST_BLOCK", "CARD_SEAL", "CARD_TRAP_DAMAGE", "BURN", "FREEZE", "BLEED", "ELECTRIC", "POISON", "DARKNESS_APPOINT"} {
					p.Effects = append(p.Effects, battleEffect{Function: fn, Kind: 2, Remaining: 5, Source: 5, RoleIndex: n + 1})
				}
				for _, param := range []string{"ATK", "INT"} {
					p.Effects = append(p.Effects, battleEffect{Function: "ATK_BREAK_FIXED", Parameter: param, Delta: -100, Kind: 2, Remaining: 5, Source: 5})
				}
			}
			if rows, err := e.executeBlessHolds("USER_ATTACK_END", 22); err != nil || finalHoldCount(rows) != 0 {
				t.Fatal("wrong trigger", err)
			}
			rows, err := e.executeBlessHolds("ENEMY_ACTION_END", 22)
			if err != nil {
				t.Fatal(err)
			}
			if _, err = encodeOptionalBattleResults(rows); err != nil {
				t.Fatal(err)
			}
			finalEqual(t, "one blessing per enemy phase", finalHoldCount(rows), 1)
			for _, p := range e.players {
				finalEqual(t, "blessing gauge", p.Burst, 30*boolInt(!hot))
				finalEqual(t, "remaining debuffs", len(p.Effects), 5)
				mod2Effect(t, p.Effects, "CARD_TRAP_DAMAGE", "")
				for _, dot := range dots {
					if dot != cured {
						mod2Effect(t, p.Effects, dot, "")
					}
				}
			}
			for _, enemy := range e.enemies[:e.enemyCount] {
				finalEqual(t, "blessing heat", enemy.Trance.Value, 800-200*boolInt(hot))
			}
			e.turn++
			e.tickBlessHolds()
		}
		finalEqual(t, "expired hold", len(e.players[0].BlessHolds), 0)
		if rows, err := e.executeBlessHolds("ENEMY_ACTION_END", 22); err != nil || finalHoldCount(rows) != 0 {
			t.Fatal("expired blessing fired", err)
		}
	}
}

func TestSanqianSupportEXTiers(t *testing.T) {
	catalog := sanqianCatalog(t)
	for job := 0; job < 4; job++ {
		for element := 0; element < 5; element++ {
			for _, love := range []int{0, 2499, 2500, 4999, 5000, 9999, 10000} {
				e, _ := finalEngine(catalog, job*3, 99873001+job*5+element, 80)
				for i := range e.players {
					e.players[i].Deck = [10]BattleCard{}
				}
				e.players[0].SupportDeck[0] = BattleCard{CardID: 99873001 + job*5 + element, CardType: 11, Level: 80, Love: love}
				if _, err := e.executePlayerSupportPassives(); err != nil {
					t.Fatal(err)
				}
				rate := 0
				if love >= 2500 {
					rate = 200
					if job == 1 {
						rate = 140
					}
				}
				if love >= 5000 {
					rate = 260
					if job == 1 {
						rate = 180
					}
				}
				if love >= 10000 {
					rate = 370
					if job == 1 {
						rate = 270
					}
				}
				count := 2
				if job == 1 {
					count = 1
				}
				if rate == 0 {
					count = 0
				}
				finalEqual(t, "EX count", len(e.players[0].Effects), count)
				for _, effect := range e.players[0].Effects {
					if effect.Function != []string{"DEF_UP_BOOST", "DAMAGE_BOOST", "ATK_UP_BOOST", "ATK_BREAK_BOOST"}[job] {
						t.Fatal("wrong EX")
					}
					finalEqual(t, "EX loyalty rate", effect.Rate, rate)
				}
				for i := 1; i < 4; i++ {
					finalEqual(t, "support EX owner only", len(e.players[i].Effects), 0)
				}
			}
		}
	}
}

func TestSanqianAttackUsesPreAttackEffects(t *testing.T) {
	catalog := sanqianCatalog(t)
	for job := 0; job < 3; job++ {
		for _, strong := range []bool{false, true} {
			e, a := finalEngine(catalog, job*3, 99873001+job*5, 80)
			chain := 1
			if strong {
				chain = 4
				e.turnActions = append(e.turnActions, battleAction{memberType: 1, cardType: 2, skill: a.skill})
			}
			selected, _ := e.selectCombatSkillBranchWithIndex(a, e.turnActions, map[string]int{a.skill.Attribute: chain})
			attackIndex := 3
			if job == 1 {
				attackIndex = 0
			} else if !strong {
				attackIndex = 2
			}
			attack := catalog.SkillRoles[selected.FunctionID][attackIndex]
			if job == 0 {
				e.players[0].BaseMagic, e.players[0].Magic = 17000, 17000
				e.players[0].Effects = append(e.players[0].Effects, battleEffect{Function: "ENCHANT", Value: 1234, Attribute: a.skill.Attribute, Remaining: 3, Kind: 1})
			}
			rows, err := e.executePlayerAction(a, map[string]int{a.skill.Attribute: chain})
			if err != nil {
				t.Fatal(err)
			}
			power := 450000 + 250000
			if job == 0 {
				power = 450000 + 200000 + 17000*20*boolInt(strong)
				finalEqual(t, "source INT unchanged", e.players[0].Magic, 17000)
				finalEqual(t, "existing enchant retained", mod2Effect(t, e.players[0].Effects, "ENCHANT", "").Value, 1234)
			}
			if job == 2 {
				power = 450000 + 200000 + 200000*boolInt(strong)
			}
			baseAttack := power * (100 + attack.ChainRate*(chain-1)) / 100
			want := baseAttack - 1000
			if job == 0 || job == 2 {
				want += 1200000 + 1000 // Full defense piercing, then the pre-attack resistance reduction.
			}
			for _, row := range rows {
				if row.Command != 60 || row.Args[2] >= 0 {
					continue
				}
				if row.Args[8] == 0 {
					got := int(-row.Args[2])
					if got != want && (job != 0 || got != want+baseAttack/2) {
						t.Fatalf("each native damage hit: got %d want %d", got, want)
					}
				}
				if row.Args[8] == 1 {
					enchant := 1234
					if job == 0 {
						enchant += 1200000
					}
					if job != 0 {
						t.Fatalf("unexpected enchant hit: %+v", row)
					}
					finalEqual(t, "enchant active on this attack", int(-row.Args[2]), enchant)
				}
			}
			if job == 1 {
				for _, kind := range []string{"PHYSICS", "MAGIC"} {
					effects := append([]battleEffect(nil), e.players[0].Effects...)
					for use := 0; use < 3; use++ {
						got := e.resolveIncomingDamageEffects(&effects, 1000000, 100000, "WIND", kind)
						if !got.BarrierTriggered || got.Damage != 0 {
							t.Fatalf("shield threshold or uses: %+v", got)
						}
					}
					got := e.resolveIncomingDamageEffects(&effects, 1000000, 100000, "WIND", kind)
					if got.BarrierTriggered || got.Damage != 1000000 {
						t.Fatalf("shield remained after uses: %+v", got)
					}
				}
			}
		}
	}
}

func sanqianValue(target, level int) int { return target - target/80*(80-level) }
