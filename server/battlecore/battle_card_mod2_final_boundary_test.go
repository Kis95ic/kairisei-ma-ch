package battlecore

import (
	"fmt"
	"testing"
)

func TestCardMod2FinalPercivalUsesCurrentHPQuarter(t *testing.T) {
	catalog := finalCatalog(t)
	for element := 0; element < 5; element++ {
		for _, level := range []int{1, 50, 99} {
			for _, hp := range []int{1, 10001, 99999} {
				t.Run(fmt.Sprintf("%d/%d/%d", element, level, hp), func(t *testing.T) {
					e, a := finalEngine(catalog, 10, finalStarts[10]+element, level)
					e.players[0].HP = hp
					if _, err := e.executePlayerAction(a, map[string]int{a.skill.Attribute: 1}); err != nil {
						t.Fatal(err)
					}
					bonus := 506*level + hp/4
					for _, p := range e.players {
						finalEqual(t, "current HP ATK", p.Attack, 10000+bonus)
						finalEqual(t, "current HP INT", p.Magic, 10000+bonus)
						finalEqual(t, "current HP DEF", p.Defense, 1000+bonus)
						finalEqual(t, "current HP MDEF", p.MDefense, 1000+bonus)
					}
				})
			}
		}
	}
}

func TestCardMod2FinalConjunctiveGates(t *testing.T) {
	catalog := finalCatalog(t)
	for _, family := range []int{2, 6, 8} {
		for element := 0; element < 5; element++ {
			for mask := 0; mask < 8; mask++ {
				t.Run(fmt.Sprintf("%d/%d/%d", family, element, mask), func(t *testing.T) {
					e, a := finalEngine(catalog, family, finalStarts[family]+element, 99)
					if mask&4 == 0 {
						for i := range e.enemies[:e.enemyCount] {
							e.enemies[i].Trance.State = 1
						}
					}
					if mask&1 != 0 {
						e.turnActions = append(e.turnActions, battleAction{memberType: 1, cardType: 2, skill: CombatSkillDefinition{Attribute: a.skill.Attribute}})
					}
					chain := 1
					if mask&2 != 0 {
						chain = 4
					}
					_, got := e.selectCombatSkillBranchWithIndex(a, e.turnActions, map[string]int{a.skill.Attribute: chain})
					want := boolInt(mask&3 == 3)
					if mask&4 != 0 {
						want += 2
						if chain < 4 {
							want = 4
						}
					}
					finalEqual(t, "AND gate", got, want)
				})
			}
		}
	}
}

func TestCardMod2FinalHeatIgnoresDisabledAndOtherStates(t *testing.T) {
	catalog := finalCatalog(t)
	for _, family := range []int{0, 7} {
		e, a := finalEngine(catalog, family, finalStarts[family], 99)
		for state := 0; state <= 3; state++ {
			e.enemies[0].Trance = battleEnemyTrance{State: state, Value: 800, NormalLimit: 1000, OverheatLimit: 1000, Reactive: &EnemyGaugeDefinition{}}
			hot := catalog.Skills[a.skill.ID][2]
			role := catalog.SkillRoles[hot.FunctionID][len(catalog.SkillRoles[hot.FunctionID])-1]
			e.executePlayerTranceRole(a, role)
			want := 800
			if state == 2 {
				want = 600
			}
			finalEqual(t, "heat state filter", e.enemies[0].Trance.Value, want)
		}
	}
}

func TestCardMod2FinalOwenCostBoundaries(t *testing.T) {
	catalog := finalCatalog(t)
	for element := 0; element < 5; element++ {
		for _, sample := range []struct{ total, branch int }{{5, 2}, {6, 2}, {7, 2}, {10, 2}, {11, 3}, {15, 3}} {
			e, a := finalEngine(catalog, 4, 10219026+element, 99)
			finalEqual(t, "Owen original cost", a.skill.Cost, 5)
			e.players[0].CardCostDown[1] = 4
			finalEqual(t, "discounted cost", e.effectiveCardCost(&e.players[0], 1, a.skill.Cost), 1)
			if sample.total > 5 {
				e.turnActions = append(e.turnActions, battleAction{memberType: 1, cardType: 2, skill: CombatSkillDefinition{Cost: sample.total - 5, Attribute: a.skill.Attribute}})
			}
			e.turnActions = append(e.turnActions, battleAction{memberType: 1, sphereSlot: 1, skill: CombatSkillDefinition{Cost: 99, Attribute: a.skill.Attribute}})
			_, branch := e.selectCombatSkillBranchWithIndex(a, e.turnActions, map[string]int{a.skill.Attribute: 4})
			finalEqual(t, "original-cost boundary", branch, sample.branch)
		}
	}
}

func TestCardMod2FinalAttackCallCoefficients(t *testing.T) {
	catalog := finalCatalog(t)
	for _, family := range []int{1, 5} {
		for element := 0; element < 5; element++ {
			for _, level := range []int{1, 50, 99} {
				e, a := finalEngine(catalog, family, finalStarts[family]+element, level)
				amount, coefficient, hits := 100000, 8, 7
				if family == 5 {
					amount, coefficient, hits = 350000, 25, 4
				}
				finalEqual(t, "CALL attack power", e.cardDisplayPower(&e.players[0], level, a.callSkill, a.callRoles), finalR(amount, level)+10000*coefficient)
				finalEqual(t, "CALL attack hits", combatParameterInt(a.callRoles[0].Parameters[4]), hits)
			}
		}
	}
}
