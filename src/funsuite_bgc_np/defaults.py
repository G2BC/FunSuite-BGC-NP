"""Default thresholds of the BGC Mining tools (T62), time limits of every tool (T88) and the CPU count
every command defaults to (T100): the tables and helpers every entry point reads.

A value flows config -> CLI flag -> adapter/rule -> package. ``config/config.yaml`` states
the same values under the same section and key names (pinned by
``tests/test_workflow_patterns.py``), the ``funsuite`` flags take their defaults from here,
and the Snakemake adapters and rules pass a flag only when its config key is set, so they
keep no copy of their own. The web runner passes none of these values, so it runs with the
package's own signature defaults, which read this table too (T97; the same test proves it by
importing the package against a table of sentinels), and it records the values in force in the
``metadata["parameters"]`` of its report (T126, decision 21; read from this table when the job
starts, never a copy).

This module imports nothing from the package, so any module can import it.
"""

from __future__ import annotations

import math
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

TOOL_DEFAULTS: dict[str, dict[str, Any]] = {
    # `funsuite antismash --annotation-profile` (full, comprehensive, standard or minimal; T258,
    # decisions 35 and 43): `full` runs 10 of antiSMASH 8.0.4's 13 analysis toggles, CASSIS included,
    # all but the bacterial-only --cb-subclusters, --rre and --tfbs (T379).
    "antismash": {"annotation_profile": "full"},
    # f-BGM (`f-bgm.py` at 1d5430b): upstream sets no default for either score option, so
    # FunSuite picks the top-ratio rule; a threshold, when given, takes precedence over it.
    # `n_submodel` 16 is upstream's default.
    "fbgm": {
        "pred_score_top_ratio": 0.01,
        "pred_score_threshold": None,
        "n_submodel": 16,
    },
    # FunBGCeX 1.0.1: upstream's own defaults (`funbgcex/main.py`).
    "funbgcex": {
        "mode": "all",
        "gap": 2500,
        "bgc_gap": 15000,
        "min_length": 200,
        "num_checked": 20,
        "min_identity": 50,
        "additional_genes": 0,
    },
    # PF05141 anchor scan (pyhmmer E-value).
    "icsbgc": {"evalue": 1.0e-4},
    # DIAMOND E-value of the MIBiG search: antiSMASH KnownClusterBlast's fixed value
    # (`mibig_blast.KCB_EVALUE`), used by `funsuite mibig-blast` and by the search inside
    # consolidation alike.
    "mibig_blast": {"evalue": 1.0e-5},
    # BiG-SCAPE 2 `--gcf-cutoffs` and `--classify`, for `funsuite bigscape` and for the
    # pre-consolidation run inside `funsuite consolidate` alike.
    "bigscape": {"cutoff": 0.30, "classify": "category"},
    # Consensus sweep merge thresholds of `funsuite consolidate`, and the farthest a starfish
    # candidate captain may lie from a BGC to be reported as its `mobilome.nearest_captain`
    # (T192, bp between the two 1-based inclusive intervals, 0 on overlap or contact; the boundary
    # is inclusive). 1000 is the user's choice of 2026-10-06, not an upstream value: starfish
    # delimits no element in one genome, so no upstream rule gives a distance.
    "consolidation": {"min_overlap_bp": 1, "min_overlap_fraction": 0.0, "captain_max_distance_bp": 1000},
    # The core extent of a consensus BGC (T443 part b, board decisions 56 and 57), three PROVISIONAL constants of the code (see
    # FIXED_SECTIONS: no flag and no config key, so no run can vary them), calibrated on the held-out genomes (T441); the
    # principal investigator may revise any of them here. `min_detector_types`: the fewest distinct detector types
    # (rule_hmm, curated_homology, learned, promoter, anchor, counted as a tier counts them: CASSIS folded into antiSMASH's
    # rule_hmm, decision 57) a gene needs to be in the core on its own. `run_gap_genes`: the most genes that meet no core rule
    # that lie between two core genes of one contiguous run; a larger gap starts a new run. `backbone_in_core`: whether a gene a
    # detector calls a core gene is in the core even when no prediction around it and no second detector type supports it (part
    # (b) added this clause; it changes no Af293 gene, and `False` gives a BGC with no such support an empty core). The rule's
    # own version (`consolidation.core_extent.CORE_RULE_VERSION`) and these numbers make `core_rule_version`, recorded with
    # every core, so a changed number is a changed version.
    "core_extent": {"min_detector_types": 2, "run_gap_genes": 2, "backbone_in_core": True},
    # The whole-sequence BGC of a Gene Prediction Starship (T589, the user's rule of 2026-10-30; a constant of the code, see FIXED_SECTIONS: no flag and no
    # config key). `enabled`: when BGC Mining's input is Gene Prediction's output (`metadata.input_from_step` `gene_prediction`) and the consolidation
    # finds no BGC from any tool, make ONE consensus BGC that spans the whole sequence with every gene of Gene Prediction (`funsuite-heuristic:whole-starship-bgc`,
    # `ConsolidatedBGC.whole_sequence`), so that BGC Annotate and the steps after it run on it; `False` keeps a zero-BGC report as before. The rule never
    # applies to an input that did not come from Gene Prediction. Its version (`consolidation.whole_sequence.WHOLE_STARSHIP_RULE_VERSION`) is recorded with it.
    "whole_starship_bgc": {"enabled": True},
    # An f-BGM call on a Gene Prediction Starship that nothing supports is evidence, not a BGC (T641, the user's decision of 2026-11-01, "Rule now, calibrate later";
    # a constant of the code, see FIXED_SECTIONS: no flag and no config key, and no numeric value: no threshold is invented). `enabled`: for an input that
    # came from Gene Prediction (`metadata.input_from_step` `gene_prediction`) an f-BGM prediction that no other BGC Mining detector's prediction overlaps and that holds
    # no putative core enzyme is kept as evidence in `metadata.fbgm_evidence_only` and is not made a consensus BGC (`funsuite-heuristic:fbgm-step0-evidence-only`);
    # `False` keeps it a BGC as before. f-BGM itself (`TOOL_DEFAULTS["fbgm"]`, `pred_score_top_ratio` 0.01) and every genome input are unchanged. Its version
    # (`consolidation.fbgm_evidence.FBGM_EVIDENCE_ONLY_RULE_VERSION`) is recorded with it. A calibrated absolute threshold is the follow-up card T647.
    "fbgm_step0_evidence_only": {"enabled": True},
    # How CoreFinder reads a Gene Prediction sequence of more CDS than the classifier scores (T637, the user's decision of 2026-11-01, D1 = B and D2 = the
    # classifier's own cap; a constant of the code, see FIXED_SECTIONS: no flag and no config key). `window_cds_max`: the most CDS of one CoreFinder input, 127 =
    # `corefinder.MAX_CDS_PER_INPUT` (BGC-Finder's 128 positions with the CLS row; a test keeps the two equal). A sequence of at most that many CDS is one input, the
    # whole sequence; a longer one is cut into ceil(n / window_cds_max) windows of consecutive CDS in coordinate order, as equal in size as possible (they differ by at
    # most one CDS), each gene labelled once by its window (`funsuite-heuristic:corefinder-windows`, `consolidation.corefinder_windows.WINDOW_RULE_VERSION`).
    "corefinder": {"window_cds_max": 127},
    # The split rule (T443 part c, board decisions 56 and 57; provisional, the principal investigator may revise a number here
    # without a code change; constants of the code, see FIXED_SECTIONS): `min_anchor_gene_distance`: two anchors fewer genes apart than
    # this (counted from one anchor gene to the next, so 2 means one gene between them) are one BGC;
    # `hybrid_candidate_kinds`: the antiSMASH candidate cluster kinds that count as "one hybrid rule" (chemical_hybrid: protoclusters
    # sharing a defining CDS; interleaved: overlapping cores; not neighbouring, which is only overlapping neighbourhoods);
    # `prevented_by_types`: the detector types whose prediction holding both anchors keeps them one BGC (empty by decision 57 for FunBGCeX,
    # and measured empty for f-BGM, CASSIS and icsBGC: `consolidation.split`). Its own version (`consolidation.split.SPLIT_RULE_VERSION`)
    # and these numbers make `split_rule_version`, recorded with every BGC.
    "split_rule": {"min_anchor_gene_distance": 2, "hybrid_candidate_kinds": ["chemical_hybrid", "interleaved"], "prevented_by_types": []},
    # The evidence tier of a consensus BGC (T443 part d, board decisions 56 and 77; provisional until T441 calibrates it, the principal investigator may
    # revise a value here without a code change; a constant of the code, see FIXED_SECTIONS: no flag and no config key). The tier is read from the detector
    # types of the genes of the BGC's core (rule_hmm, curated_homology, learned, promoter, anchor; CASSIS folded into antiSMASH's rule_hmm as the core and
    # decision 56 fold it). `multi_evidence_min_types`: the fewest distinct detector types (as a tier counts them) for `multi_evidence`; one type is
    # `single_evidence`. `anchor_only_types`: a BGC whose every type (as a boundary counts them, CASSIS apart) is one of these is `anchor_only`: an icsbgc
    # anchor gene or a cassis.pl window and nothing else, "never above the lowest tier" (decision 56). The rule's own version
    # (`consolidation.evidence_tier.TIER_RULE_VERSION`) and these values make `evidence_tier_version`, recorded with every BGC.
    "evidence_tier": {"multi_evidence_min_types": 2, "anchor_only_types": ["anchor", "promoter"]},
    # Chemical Structure structure routing (T228, decisions D7 and D17, answer 8 of 2026-10-08): two constants of the code, not
    # options (see FIXED_SECTIONS). `min_at_modules`: the fewest A-T modules, the initiation module counted, an NRPS
    # assembly line must have for gate G1. `assembly_cap`: the most RAIChU assemblies one BGC may cost where its
    # predictors disagree about a substrate, the top (headline) assembly included (T234): up to it every combination of
    # the options is assembled; above it none is, the top assembly stands and the record says so.
    "structure_routing": {"min_at_modules": 2, "assembly_cap": 8},
    # The KnownClusterBlast data built from MIBiG 5.0rc1 (T536, `kcb_mibig5`; a constant of the code, see FIXED_SECTIONS, read only
    # by `funsuite setup --tools kcb_mibig5`). `max_entry_genes`: an entry whose GenBank file comes from NCBI and holds more proteins
    # than this is not a biosynthetic gene cluster but a record that is a genome (MIBiG 5.0rc1's BGC0003249, `AP025668` with no
    # coordinates, is a Streptomyces chromosome of 7,536 proteins; a reference of that size collects hits from every query and
    # outranks the real references, measured on Af293); it is left out and said so in the manifest. The largest entry of
    # antiSMASH's released 4.0 data has 115 proteins and the largest other NCBI-route entry of 5.0rc1 has 84.
    "kcb_mibig5": {"max_entry_genes": 250},
    # Chemical Structure substrate selection (T453, board decision 56, answer Q7): which of an A domain's predictor calls the structure uses.
    # Constants of the code, not options (see FIXED_SECTIONS), PROVISIONAL until T441's precision-against-vote-fraction curve
    # replaces `paras_vote_fraction_floor` (the lowest bin whose precision is 0.80 or more); `version` changes whenever a number
    # or the order does, and the report records both. `order`: the predictors' order of preference, PARAS first (antiSMASH's
    # NRPSPredictor, then the Stachelhaus-NN match, then MASPR); a call that is none of them is a predictions file the user gave
    # and keeps its place before all of them. `paras_vote_fraction_floor`: a PARAS vote fraction (the share of its 1000 trees that
    # vote for the substrate: a monotone score, not a calibrated probability) at or above it puts PARAS's call first; a PARAS call
    # below it, and any PARASECT call (an interaction probability no floor was decided for), goes after the other predictors and
    # is used only where none of them can be drawn. `paras_alternative_min_vote_fraction` / `paras_alternatives_kept`: of PARAS's
    # top 5 a substrate under that vote fraction is dropped from the call's alternatives and at most that many are kept
    # (the full top 5 stays in `metadata.paras_domain`).
    "substrate_selection": {
        "version": "1",
        "order": ["PARAS", "antiSMASH", "Stachelhaus-NN", "MASPR"],
        "paras_vote_fraction_floor": 0.60,
        "paras_alternative_min_vote_fraction": 0.05,
        "paras_alternatives_kept": 3,
    },
    # BGC Annotate (spec docs/bgc_annotate.md §5 rule 4): the thresholds of the annotators, constants of the code (see
    # FIXED_SECTIONS) until T282 calibrates them on the gold set. A known-ortholog TF match (T276, `tf_known_ortholog`):
    # the DIAMOND identity and the query and target coverage a match to a known regulator needs (the annotation pack's
    # card B02; spec §5: such a match is E3, never E2). The catalytic-integrity annotator (T277, spec §4.4): a domain
    # whose alignment spans less of its Pfam model than `integrity_min_model_coverage` is `truncated_model` (the
    # annotation pack's 70 %). The characterized-reference annotator (T270, `ref_hit`, spec §5): a hit to an experimental
    # reference at `ref_hit_e1_min_identity` with query and target coverage >= `ref_hit_e1_min_coverage` is an E1
    # candidate, another hit at `ref_hit_e3_min_identity` is E3, one below it E4 (the annotation pack's card A03). The
    # TCDB annotator (T274, `transporter_tc` / `transporter_substrate`, spec §21): DIAMOND's best hit to a TCDB protein
    # transfers its TC family at `tcdb_family_min_identity` with query coverage >= `tcdb_family_min_q_coverage` and target
    # (subject) coverage >= `tcdb_family_min_t_coverage` (T485, comparison row B13), its
    # subfamily at `tcdb_subfamily_min_identity` with query and target coverage >= `tcdb_subfamily_min_coverage`, and its
    # system's substrates at `tcdb_substrate_min_identity` with both coverages >= `tcdb_substrate_min_coverage` (the
    # annotation pack's card A06). The P450 annotator (T278, spec §22): a characterized reference names a P450's
    # housekeeping class or its secondary-metabolite cluster at `p450_reference_min_identity` (spec P1's P450 identity,
    # 0.70) with query and target coverage >= `p450_reference_min_coverage` (the E1 coverage); the P450s of a sample are
    # grouped by MMseqs2 at each identity of `p450_project_group_identities` with both coverages >=
    # `p450_project_group_min_coverage` (the card's 40 % and 55 %, 80 %).
    "bgc_annotate": {
        # T621 (board decision 70, D-O5): a Starship captain-family gene (Pfam gathering cut-off or starfish's YR profile) whose protein covers at least this share of the
        # family model gets the role starship_machinery. PROVISIONAL (T441 calibrates); recorded on the rows it gives.
        "starship_min_domain_coverage": 0.5,
        "tf_known_ortholog_min_identity": 0.40,
        "tf_known_ortholog_min_coverage": 0.60,
        # T484 (annotation pack of 2026-10-28, comparison row B24): whether a DNA-binding family whose list entries are all
        # InterPro homologous superfamilies counts as a DNA-binding domain by itself (True, today's behaviour, decision 42 kept all
        # fourteen superfamilies as they are). False: such a family counts only beside another DNA-binding family of the list; on
        # its own it is held back to a conditional family (E4, no `tf` call). The user decided on 2026-10-29 (board decision 61, card
        # T523, option A, against the orchestrator's recommendation) that it stays True; no behaviour changed. It changes the
        # transcription_factors rows, so it is in that annotator's cache key.
        "tf_superfamily_only_counts_as_dbd": True,
        "integrity_min_model_coverage": 0.70,
        "ref_hit_e1_min_identity": 0.50,
        "ref_hit_e1_min_coverage": 0.80,
        "ref_hit_e3_min_identity": 0.30,
        # T468 (board decision 61, the user's answer of 2026-10-29: "Swiss-Prot high similarity, restricted to fungi, should give E1";
        # "Split: level vs function"). E1 is split into THE LEVEL and THE FUNCTION THAT TRANSFERS. The level: a hit at the E1
        # thresholds to a reference with experimental evidence of its function is an E1 candidate. For a Swiss-Prot Fungi entry
        # (read per claim, T445) that is an experimentally evidenced (ECO:0000269) claim of a category of `ref_hit_e1_claim_categories`
        # (T526, the user's answer of 2026-10-29: the four that say something about the function, activity, activity_hedged,
        # pathway_membership and phenotype; a localisation or an `other` statement alone is no level), or an EC number with experimental
        # evidence of its own (T490); for a MIBiG gene a function recorded with any evidence method; for MITE a reaction evidence code
        # other than inference. A reference whose function rests on similarity (ECO:0000250, 305, ...) never gives E1. The function:
        # a reaction class, an EC number (the REF family of the EC consensus, P17) and a reference product name (P18 rung N3) transfer
        # only from a SHOWN ACTIVITY: for Swiss-Prot an experimentally evidenced claim of a category of
        # `ref_hit_activity_claim_categories` (a CATALYTIC ACTIVITY line with ECO:0000269 is one; its EC numbers all transfer); for MIBiG
        # a gene function with one of `ref_hit_activity_methods` (a knock-out or another in vivo study shows the gene is needed for a
        # product, not what it does); for MITE any experimental reaction code, as before. `ref_hit_ec_own_evidence_transfers` (T526,
        # the user's answer "Only CATALYTIC ACTIVITY", False): an EC number tagged ECO:0000269 on the DESCRIPTION line of an entry that
        # claims no activity does not transfer (True: it does, as T468 first built it; the ECs of a CATALYTIC ACTIVITY line with that
        # evidence always transfer, they make the entry an activity). The categories are the words of `refhits_claims` and the methods
        # those of MIBiG's gene-function schema: the lists are the PI's to narrow.
        # `ec_ref_require_shown_activity` (T526, the user's answer "Any experimental entry", against the recommendation: False): the REF
        # family proposes every EC of the best Swiss-Prot hit, as T474 built it; True: only the ECs that transfer (the hit's
        # `ec_transferable`). The rows keep the reference's metadata either way.
        "ref_hit_e1_claim_categories": ["activity", "activity_hedged", "pathway_membership", "phenotype"],
        "ref_hit_activity_claim_categories": ["activity"],
        "ref_hit_activity_methods": {"MIBiG": ["Activity assay", "Heterologous expression"]},
        "ref_hit_ec_own_evidence_transfers": False,
        "ec_ref_require_shown_activity": False,
        # The three floors of a TC family, calibrated by T538 (the transporter part of T282; resources/tcdb/floor_calibration.json, which
        # tests/test_tcdb_floor_calibration.py keeps equal to these numbers, tests/benchmark/tcdb_floor_calibration.py makes): on
        # held-out reviewed fungal proteins (the pinned Swiss-Prot Fungi 2026_03, each searched against TCDB without itself and its >= 95 %
        # neighbours), the floors with the highest precision of the end-to-end call (a TC family and a transmembrane helix) among those that
        # call a TC family for at least 99 % of the known Pezizomycotina transporters with a helix. The identity floor was 0.25 and the
        # query-coverage floor 0.60 (the annotation pack's, never measured); both are lowered, so a divergent real transporter (the Af293
        # cation diffusion facilitator AFUA_6G00440, best hit 2.A.4.5.5 at identity 0.388 over 54.7 % of the protein) keeps its TC family
        # and, with a transmembrane segment, its transport role (T522). The target-coverage floor, T485's 0.40 (the R. edulis report's,
        # kept as provisional by the user, board decision 61), is confirmed: a higher one raises the precision over the pooled gold set
        # (0.60: 0.857 against 0.727) but loses real transporters of the target clade (0.50 loses Af293's 12-helix MFS AFUA_6G06730, 0.60
        # also its ABC AFUA_3G03430 and its MFS AFUA_8G02460 and AFUA_8G06410) and the recall of the known Pezizomycotina transporters falls
        # to 0.95. The cost of the lower floors, stated in the record: over the gold set the false calls on proteins with a helix rise from
        # 133 to 199 (a precision of the end-to-end call of 0.79 to 0.73), mostly TCDB families that hold enzymes (card T539). These are
        # thresholds of the rows, so a cached tcdb tree searches again (the cache key holds them: seconds, no other annotator is touched).
        "tcdb_family_min_identity": 0.20,
        "tcdb_family_min_q_coverage": 0.40,
        "tcdb_family_min_t_coverage": 0.40,
        # The identity waiver of the two coverage floors (T539, the user's decision of 2026-10-29, option B; resources/tcdb/transport_call_calibration.json,
        # which tests/test_tcdb_transport_calls.py keeps equal to these two numbers, tests/benchmark/tcdb_transport_calls.py makes): a best hit at an
        # identity of at least `tcdb_family_coverage_waiver_min_identity` gets its TC family whatever its query and target coverage (the identity
        # floor above is never waived; the subfamily and substrate levels keep their own coverages). Chosen on T538's gold set and hold-out by the
        # rule of `bgc_annotate/tcdb_transport.choose_waiver`: among the identities whose end-to-end precision is within 0.005 of the precision
        # without the waiver, the one that calls the most transporters (do not miss one): 0.30 calls 13 more of the 562 gold transporters with a
        # helix (95 % interval of the gain 1.1 to 3.7 points) for 2 more false calls (precision of the end-to-end call -0.3 points, [-0.9, +0.04]),
        # and recovers Af293's MFS transporters AFUA_5G10140 (identity 0.709 over 80.3 % of the protein, 34.6 % of the long TCDB entry 2.A.1.3.68, under the
        # target-coverage floor) and AFUA_8G00140. The rule chooses 0.25, 0.30 and 0.35 in 39 %, 37 % and 20 % of the bootstrap resamples. A waived row
        # whose hit casts no transport vote is ignored by reconciliation (the waiver mints no evidence for a protein that is no transporter).
        # `..._waiver` False turns it off (the floors alone, as T538 left them). The two numbers are in the tcdb annotator's cache key, so a cached
        # tree searches TCDB again.
        "tcdb_family_coverage_waiver": True,
        "tcdb_family_coverage_waiver_min_identity": 0.30,
        "tcdb_subfamily_min_identity": 0.40,
        "tcdb_subfamily_min_coverage": 0.70,
        "tcdb_substrate_min_identity": 0.60,
        "tcdb_substrate_min_coverage": 0.80,
        "p450_reference_min_identity": 0.70,
        "p450_reference_min_coverage": 0.80,
        "p450_project_group_identities": [0.40, 0.55],
        "p450_project_group_min_coverage": 0.80,
        # The EC-predictor annotator (T471, spec §26, board decision 58): HIT-EC's probability above which a class is called. The
        # rule is the one of upstream's Demo.ipynb (`thresh=0.4`, `probs_l4 > thresh`: a class whose sigmoid is strictly above it);
        # it is applied at the four levels of the EC hierarchy, a full EC from level 4, else a partial EC from the deepest level
        # that has a class above it (FunSuite's rule). Calibrated by T441: the R. edulis annotation moved from 865 proteins with a
        # consensus complete EC at 0.4 to 858, 831 and 790 at 0.5, 0.7 and 0.9.
        "hitec_min_probability": 0.4,
        # The transporter annotator (T540, spec §30, the user's answers of 2026-10-29): ConTP has NO "not a transporter" output (it names the nearest
        # of its 1,064 TC prototypes for every protein), so a ConTP "call" is a rule of FunSuite's (`funsuite-heuristic:contp-distance-cutoff`):
        # the distance from the protein's projected embedding to its nearest TC prototype (the Euclidean distance between L2-normalised vectors, 0 to
        # 2) is at most this value. PROVISIONAL until T282 / T538 calibrate it on held-out genomes: 0.55 is the 99th percentile of the distance of
        # ConTP's own held-out test transporters to their prototype (500 sampled from its TC test split), and on Af293 it calls 85 % of the genes
        # TCDB and a transmembrane segment make transporters and 6 % of the enzymes and transcription factors (card T540, Outcome). A row exists for
        # a protein within it; every protein's distance is kept in the chunk, so changing the value re-reads the kept answers and runs no model.
        "contp_max_distance": 0.55,
        # Upstream's multi-label rule for the substrate head (script/predict.py, the paper's supplement: "softmax >= 0.034 with an argmax
        # fallback"): a substrate is listed when its probability under softmax(-distance) is at least this value, the top one otherwise.
        "contp_substrate_min_probability": 0.034,
        # The PHI-base annotator (T679, board decision 79; spec docs/bgc_annotate.md §32): the floors of a `phi_hit` row's level hint, MEASURED by T688 (measurement 1,
        # 2026-11-05, resources/virulence/phibase_transfer_calibration.json, tests/benchmark/virulence_calibration.py m1; spec §32.14) and kept equal to that record by
        # tests/test_virulence_calibration.py. By host track (plant, animal), phenotype class of the reference (`strong`: loss of pathogenicity or an effector phenotype;
        # `weak`: reduced or increased virulence; `negative`: the tested negative, evidence against) and relation of the reference's pathogen to the genome's (`same_genus`,
        # `other_genus` of Pezizomycotina, `outside_pezizomycotina`, and `near_identical`: a hit at >= 0.95 identity to another record, which the hold-out of the measurement
        # keeps out of the first three). `e2` / `e3` are the floors of the level (identity, the smaller of the two coverages, bit score); `None` means the measurement found
        # no floor at which the level is reliable (a lower 95 % bound of the precision of 0.85 for E2, 0.75 for E3 and above the prevalence of the track's gold set; T716's measurement 1b read the same strata
        # against realistic negatives at a positive rate of 0.05 and found no floor on either track; since 2026-11-05 (board decision 82, the user's answer to T719, option B) 1b decides the plant track as well
        # as the animal one, so this table is measurement 1's only for the strata 1b cannot evaluate (the near-identical hits and the tested negatives) and 1b's for the rest: plant keeps the near-identical floors alone,
        # every other homologue is E4 and a `candidate`), so the level is never reached there and the hit is E4: all of the animal track, the plant track's homologues and every tested negative. Coverage 0.50 and no bit score floor are the search's own
        # (`--query-cover 50 --subject-cover 50`): measured and not adopted (measured on measurement 1's floors, before 1b took the plant track: for 6 of the 8 strata with an E3 floor no coverage or bit score floor adds 0.03 to the lower bound; the other two,
        # plant strong x outside Pezizomycotina and plant weak x another genus, gain 0.03 and 0.04 and are in the record's `tightening_at_e3`). No row is E1 at first release.
        # Measured again on 2026-11-20 on the partitions of builder version 2 (T700: the proteins read through NCBI Protein are in them): the floors are the same, only the counts behind them moved.
        # These decide only how DIAMOND's kept tables are read (the reading key), so a new value re-reads the cached chunks and runs no search.
        "phibase": {
            "measurement": {"id": "1", "measured_on": "2026-11-20", "record": "resources/virulence/phibase_transfer_calibration.json"},
            "floors": {
                "plant": {
                    "strong": {
                        "same_genus": {"e2": None, "e3": None},
                        "other_genus": {"e2": None, "e3": None},
                        "outside_pezizomycotina": {"e2": None, "e3": None},
                        "near_identical": {"e2": {"identity": 0.95, "coverage": 0.50, "bitscore": 0.0}, "e3": {"identity": 0.95, "coverage": 0.50, "bitscore": 0.0}},
                    },
                    "weak": {
                        "same_genus": {"e2": None, "e3": None},
                        "other_genus": {"e2": None, "e3": None},
                        "outside_pezizomycotina": {"e2": None, "e3": None},
                        "near_identical": {"e2": None, "e3": {"identity": 0.95, "coverage": 0.50, "bitscore": 0.0}},
                    },
                    "negative": {
                        "same_genus": {"e2": None, "e3": None},
                        "other_genus": {"e2": None, "e3": None},
                        "outside_pezizomycotina": {"e2": None, "e3": None},
                        "near_identical": {"e2": None, "e3": None},
                    },
                },
                "animal": {
                    "strong": {
                        "same_genus": {"e2": None, "e3": None},
                        "other_genus": {"e2": None, "e3": None},
                        "outside_pezizomycotina": {"e2": None, "e3": None},
                        "near_identical": {"e2": None, "e3": None},
                    },
                    "weak": {
                        "same_genus": {"e2": None, "e3": None},
                        "other_genus": {"e2": None, "e3": None},
                        "outside_pezizomycotina": {"e2": None, "e3": None},
                        "near_identical": {"e2": None, "e3": None},
                    },
                    "negative": {
                        "same_genus": {"e2": None, "e3": None},
                        "other_genus": {"e2": None, "e3": None},
                        "outside_pezizomycotina": {"e2": None, "e3": None},
                        "near_identical": {"e2": None, "e3": None},
                    },
                },
            },
        },
        # KO support (T493, decisions 58 and 59, spec §6.2 P4 and §27.9): an eggNOG-mapper KEGG ortholog is supported by a KofamScan row of
        # the same KO whose score is at least this fraction of the KO's own threshold (an assigned row is at 1.0 or more; the R. edulis
        # audit's F20: under one half it is no support). Read by reconciliation (the specificity-flagged, unsupported KOs inform no
        # level; P4 moves a role only for a supported KO) and by the KofamScan summary's bands. T282 calibrates it.
        "ko_support_min_score_ratio": 0.5,
        # The EC consensus (policy P17, T474, board decision 58 U2, spec §6.2 and §23.12; PROVISIONAL, T441 and T282 calibrate every
        # number here). `GeneAnnotation.ec` holds an EC only when at least `ec_consensus_min_families` independent METHOD FAMILIES
        # (orthology, characterised reference, learned predictor, specialised family classifier: each votes once whatever its
        # members) support it, a family supporting an EC node when it proposes the node or one of its descendants. The R. edulis
        # annotation (Table S-F3) required 2 of its 3 votes. `ec_consensus_min_depth`: an EC node of fewer fields is never reported
        # (3.2.-.- says little; a depth-3 partial EC is reported only when no accepted complete EC lies below it).
        # `ec_consensus_block_on_degraded`: an accepted EC is rejected when T277 reads the catalytic domain of the class that
        # carries its prefix as `degraded` (homology and ML cannot see a destroyed active site, EnzymARC, Sartori et al. 2026).
        "ec_consensus_min_families": 2,
        "ec_consensus_min_depth": 3,
        "ec_consensus_block_on_degraded": True,
        # The ML family's floor: a HIT-EC row votes when its probability reaches it (HIT-EC's own rows already start at
        # `hitec_min_probability`; raising this keeps the rows and narrows the vote: the sweep 0.4, 0.5, 0.7, 0.9 of T441).
        "ec_ml_min_probability": 0.4,
        # The REF family's vote: the best Swiss-Prot Fungi hit with BOTH coverages at least this (decision 56's "both coverages 0.80
        # or more"), each of its ECs cut to the depth `ec_depth_by_relation` gives for the hit's taxon relation and identity.
        "ec_ref_min_coverage": 0.80,
        # Decision 56 (development plan §7 Q2, T438): EC digits by the reference's taxon relation (T437) and the hit's identity, as
        # [minimum identity, digits] rows from the strictest down (the first row the identity reaches decides; an identity under
        # every row gives no EC, decision 56's "any | below 0.40 | none"). R2 and R3 share their rows. The family-specific rows
        # stay empty until T441 and T282 calibrate them. The relation is the `taxon_relation` qualifier of a `ref_hit` row (T437,
        # `taxon_relation`); a hit whose relation is `not_assessed` (the genome records no taxon, or the reference's taxon does not
        # resolve) takes the row `ec_depth_default_relation` says, R4, the most conservative; so does a relation this table does
        # not list (decision 56 gives R5 no row).
        "ec_depth_default_relation": "R4",
        "ec_depth_by_relation": {
            "R0": [[0.98, 4]],
            "R1": [[0.80, 4], [0.60, 3]],
            "R2": [[0.70, 4], [0.50, 3], [0.40, 2]],
            "R3": [[0.70, 4], [0.50, 3], [0.40, 2]],
            "R4": [[0.60, 3], [0.40, 2]],
        },
        # Predicted product names (policy P18, T476, board decision 58 U3, spec section 29; PROVISIONAL, T441 and T282 calibrate every
        # number here). Rung N3 names a gene from its confirmed E1 Swiss-Prot Fungi reference only when the hit's identity reaches the
        # floor of the hit's taxon relation (decision 56's four-digit identities, `product_ref_min_identity_by_relation`: R0 and R1
        # 0.80, R2 and R3 0.70; a relation with no row, R4 and R5, transfers no name; a hit whose relation is `not_assessed` (T437:
        # the genome's taxon is not recorded, or the reference's does not resolve) takes the 0.80 row) and both coverages reach `product_ref_min_coverage`. A name
        # specific to one pathway (a biosynthesis protein, a compound's name) transfers only from the gene's own record: identity
        # at least `product_own_record_min_identity` and both coverages at least `product_own_record_min_coverage`. Rung N6 names a
        # gene after an InterPro Family entry when the member signatures of the entry cover at least `product_family_min_coverage`
        # of the protein. Rung N1 names a gene after at most `product_enzyme_max_ecs` accepted complete ECs (one: the ENZYME name;
        # two: "bifunctional a/b"; more: no N1 name). A FunSuite-named CDS cites at most `product_max_inferences` /inference values.
        "product_ref_min_identity_by_relation": {"R0": 0.80, "R1": 0.80, "R2": 0.70, "R3": 0.70, "not_assessed": 0.80},
        "product_ref_min_coverage": 0.80,
        "product_own_record_min_identity": 0.98,
        "product_own_record_min_coverage": 0.95,
        "product_family_min_coverage": 0.60,
        "product_enzyme_max_ecs": 2,
        "product_max_inferences": 4,
        # A characterized gene takes its gene symbol and product from the source that records it (policy P18 rung N0b, `bgc_annotate/characterized_gene.py`): a gene that is the SAME PROTEIN as a
        # characterized gene of the SAME SPECIES, not a homology transfer. A Swiss-Prot Fungi hit counts at an identity of at least `characterized_min_identity` (S1's mean-identity floor and the
        # benchmark's neighbour rule), both coverages of at least `characterized_min_coverage` and a taxon relation in `characterized_relations` (R0 own record, R1 same strain, R2 same species);
        # so does a FunBGCs gene that an S1 curated match pairs with the gene (an S2 pair never does) at the same numbers. PROVISIONAL until T441 and T282 calibrate every number here.
        "characterized_min_identity": 0.95,
        "characterized_min_coverage": 0.80,
        "characterized_relations": ["R0", "R1", "R2"],
        # The syntenic orthologue relation (T605, board decision 68, `bgc_annotate/syntenic_ortholog.py`): a pair of an S1 or S2 curated match (a gene of the BGC and the gene of the
        # reference entry the one-to-one matching paired, inside a locus that is complete and keeps the reference's order) counts for the naming rung N1b and for P1's syntenic role
        # vote at an identity of at least `syntenic_min_pair_identity`: the floor the pairs themselves are made at (`mibig_entry_min_identity`, 0.30), because the match label
        # already asks 0.95 (S1) or 0.80 (S2) of what matters and the place in the locus is the evidence beside the identity. PROVISIONAL until T607 measures the pairs under
        # leave-own-species-out.
        "syntenic_min_pair_identity": 0.30,
        # The taxon relation of a reference hit to the genome (T437, board decisions 56 and 57, audit C03; `taxon_relation`,
        # PROVISIONAL, the principal investigator may revise a number without a code change). R0 (the genome's own record) is the
        # same strain-level taxid with the hit's identity at least `taxon_own_record_min_identity` and BOTH coverages at least
        # `taxon_own_record_min_coverage` (plan §7 Q4). `reference_non_independent_relations`: the relations whose hits count by
        # default but are flagged `non_independent` (decision 56: same strain and same species), and that reconciliation leaves out of
        # the second reading it makes for `level_independent` ("E1: 72 (29 with non-self donors)").
        "taxon_own_record_min_identity": 0.98,
        "taxon_own_record_min_coverage": 0.95,
        "reference_non_independent_relations": ["R0", "R1", "R2"],
        # The rule that lets a MIBiG KnownClusterBlast hit NAME its BGC (T479, board decisions 56 and 58, comparison rows C14-C16;
        # PROVISIONAL, the principal investigator may revise a number here without a code change; `consolidation.mibig_label`).
        # It runs in BGC Mining's consolidation, because Chemical Structure reads its result (`label_eligible`) from the
        # consolidated report and never from BGC Annotate, and BGC Annotate applies the same functions to every ranked reference
        # of an antiSMASH region. `mibig_label_min_ref_genes`: a reference of fewer genes is `weak_small_reference` (a 1-gene
        # reference reads "100 %" from one hit; MIBiG 4.0's KnownClusterBlast set holds 65 of 1 gene and 53 of 2).
        # `mibig_label_require_core_match`: a core gene of the BGC must be among the genes the reference paired (not for a RiPP
        # reference whose precursor no query matched: `ripp_core_rule_exempt`). `mibig_label_min_query_coverage`: the paired
        # query genes over the genes the basis names (decision 56). `mibig_label_query_coverage_basis` is that denominator (T503,
        # board decision 61, the principal investigator's choice of 2026-10-29): `core`, the genes of the BGC's core extent (T443
        # part b: the genes the detectors agree on), not `envelope`, the union of the tools' spans, which on Af293 holds 26 to 38
        # genes and vetoed four clear analogues whose reference is matched 3 of 4 to 6 of 6 (the number stays 0.20).
        # `mibig_label_min_similarity_one_to_one`: the floor of decision 58 on the share of the reference's genes a maximum
        # one-to-one matching pairs; exactly at it a hit is `borderline`.
        "mibig_label_min_ref_genes": 3,
        "mibig_label_require_core_match": True,
        "mibig_label_min_query_coverage": 0.20,
        "mibig_label_query_coverage_basis": "core",
        "mibig_label_min_similarity_one_to_one": 0.50,
        # BGC-level similarity to the fungal entries of MIBiG 5.0rc1 from the `ref_hit` rows `reference_homology` already writes
        # (T480, board decision 58 U4, the *R. edulis* method of §19: DIAMOND hits, one-to-one matching, the label rule; PROVISIONAL;
        # `bgc_annotate.mibig_entry_similarity`). A pair (a BGC gene, a reference gene of the entry) is a `ref_hit` of the `mibig`
        # database at identity of at least `mibig_entry_min_identity` and query coverage of at least `mibig_entry_min_query_coverage`
        # (the search itself keeps only hits with both coverages of 0.50 or more, so the second is the *R. edulis* number written
        # down, not a filter this step adds). The eligibility of an entry is T479's rule with T479's `mibig_label_*` numbers.
        # `mibig_entry_query_coverage_basis` is the denominator of that rule's query-coverage floor: `envelope` (the genes of the
        # BGC) or `core` (the genes of the core extent of T443 part b, the one-to-one similarity unchanged). It is `core`, the same
        # denominator as `mibig_label_query_coverage_basis` above (T503, board decision 61): a test keeps the two equal, so the
        # MIBiG 4.0 and the MIBiG 5.0rc1 sides of the analogue read one denominator.
        "mibig_entry_min_identity": 0.30,
        # T523 (board decision 61, the user's answer of 2026-10-29 on T480, option B): a `mibig_entry_similarity` row is kept only when at
        # least this many genes of the BGC are matched one to one to the entry's genes (the size of the maximum bipartite matching); an
        # entry with fewer is left out and counted in the annotator's summary. A row of one matched gene can never be eligible under
        # T479's rule (a reference of at least `mibig_label_min_ref_genes` genes and `mibig_label_min_similarity_one_to_one` of them
        # matched), so the floor changes no chosen analogue and no `known_cluster` (the analogue counts the entries left out per BGC,
        # `MibigAnalogue.judged_below_floor`); on Af293 it drops the 1,588 one-gene rows of the 1,980 rows T480 gave (392 are left; the
        # report 20.6 -> 15.7 MB).
        "mibig_entry_min_matched_genes": 2,
        "mibig_entry_min_query_coverage": 0.25,
        "mibig_entry_query_coverage_basis": "core",
        # BGC-level similarity to the entries of FunBGCs, from the same `ref_hit` rows (T598, curated pack 2026-10-30, board decision 68; PROVISIONAL, the
        # numbers of T480's MIBiG side written again so T441 / T600 can move each source alone; `bgc_annotate.funbgcs_entry_similarity`). A pair (a BGC
        # gene, a gene of a FBGC entry) is a `ref_hit` of the `funbgcs` database at identity of at least `funbgcs_entry_min_identity` and query coverage of
        # at least `funbgcs_entry_min_query_coverage` (the search keeps both coverages at 0.50 or more already); the entry's gene count is the number of
        # its genes in the curated FunBGCs table of `funsuite setup --tools curated_bgc` (T596). An entry is a row only when the maximum one-to-one matching
        # pairs at least `funbgcs_entry_min_matched_genes` genes (the same floor, with the same reason, as `mibig_entry_min_matched_genes`), and it may name
        # the BGC under T479's rule with T479's `mibig_label_*` numbers, its query-coverage floor read on `funbgcs_entry_query_coverage_basis` (`core` like
        # the MIBiG side, T503). FunBGCeX's own call (identity >= 45 %, alignment >= 50 % of the reference, mean identity x genes hit / genes) is a different
        # number: it is recorded beside the row, never recomputed. Derived rows are made again on every run, never cached.
        "funbgcs_entry_min_identity": 0.30,
        "funbgcs_entry_min_matched_genes": 2,
        "funbgcs_entry_min_query_coverage": 0.25,
        "funbgcs_entry_query_coverage_basis": "core",
        # The collinearity of a curated match (T599, curated pack 2026-10-30, `funsuite-heuristic:curated-collinearity`, `consolidation/curated_synteny.py`): the order metrics
        # of a match (Kendall tau of the BGC order against the reference order, inversions, collinear blocks) are made only over at least this many pairs that have a place
        # in the BGC and a place in the reference (the card's "null below 3 pairs": two pairs give a tau of -1, 0 or 1 whatever they are). A number of the definition, not a
        # threshold of a decision: nothing is judged or filtered with it.
        "curated_collinearity_min_pairs": 3,
        # The memory the container engine must report (`docker info` MemTotal, `podman info` host.memTotal) for a run that
        # includes DeepTMHMM2 (T482, annotation pack of 2026-10-28, comparison row C03): below it the pre-flight refuses the run,
        # naming this number, instead of letting Nextflow's executor be floored to the 8 GiB DeepTMHMM2's task asks (`mem_high`,
        # `LARGEST_TASK_MEMORY_MB`) on an engine that cannot hold it (the R. edulis run lost 4 batches and aborted 2). T482 set it
        # at 7,680 MiB from Af293's peak (7.4 GB = 6.9 GiB on chromosome 6, 13 chunks, T256; 6.99 GB on the 177 BGC proteins, T316,
        # plus about 0.5 GiB for the engine's own processes), which admitted Docker Desktop's "8 GB" setting (MemTotal 7,934 MiB).
        # T760 (the user's decision of 2026-11-08: "double this threshold, at least. Many fungal genomes are bigger than Af293")
        # doubles it to 15,360 MiB after the BGC proteins of Rickiella edulis (514 proteins, the longest 5,677 residues) took
        # DeepTMHMM2, the only container running, past 8.3 GiB in that 7,934 MiB VM (7.36 GiB resident and 0.93 GiB swapped, still
        # growing) until the kernel killed it 95 minutes into the run. The "8 GB" setting is refused now; the "16 GB" one is
        # expected to report about 15.9 GiB (not measured). Apptainer and Singularity run on the host and report no engine memory:
        # not checked. A native run (T657) reads the host's usable memory against the same number.
        "deeptmhmm2_min_engine_memory_mb": 15360,
        # The SignalP 6 model mode InterProScan runs (T482, comparison row C02): `fast` (the distilled model) or `slow-sequential`
        # (the full model, run sequentially: the RAM of `fast`, about six times slower, SignalP 6's README), the latter only when
        # the licensed copy holds `ensemble_model_signalp6.pt` (the pre-flight says so otherwise). `slow` (the full model in parallel,
        # more than 14 GB of RAM) is refused. `funsuite setup` writes it into InterProScan's `licensed.conf`, the run record and the
        # `interproscan_ingest` cache key name it (`licensed`), so another mode is another InterProScan run.
        "signalp6_mode": "fast",
        # GO over-propagation (T483, annotation pack of 2026-10-28, comparison row A05): a protein with more than this many
        # non-redundant GO terms from an annotator that transfers them by orthology (eggNOG-mapper: the terms of its orthologous
        # groups, an ancestor of another of them left out) has all of that annotator's GO rows tagged `go_bulk_transfer`. The
        # number is the *R. edulis* annotation's (95 genes above it, of 8,532 with an eggNOG group; user decision of 2026-10-27,
        # Methods Report v3 section 14). The rows are unchanged but for the tag (go_ontology.stamp_rows).
        "go_bulk_transfer_max_terms": 50,
        # The GO terms of the genes counted by GO slim and tested for over-representation (T792, `bgc_annotate/go_summary.py`, `metadata.reconciliation.go_terms`; a constant of the code: no
        # flag and no config key; PROVISIONAL until calibrated, the numbers are the proposal's). `alpha`: a term is kept when its Benjamini-Hochberg adjusted p-value (within a group and an
        # aspect) is below it. `min_genes_genome` and `min_genes_sequence`: the fewest genes of a group that must carry a term for it to be tested, for the clusters of a class of a genome and for
        # a cluster of a Gene Prediction input (one element holds few genes). `slim_subset`: the `subset:` of go-basic.obo whose terms are counted by gene (the yeast slim, which SGD maintains: a
        # fungal one; the generic slim counts terms no fungus has, photosynthesis and plastid). `lowest_listed`: the lowest p-values of a group with no significant term that are kept beside it.
        "go_enrichment": {
            "alpha": 0.05,
            "min_genes_genome": 3,
            "min_genes_sequence": 2,
            "slim_subset": "goslim_yeast",
            "lowest_listed": 6,
        },
        # Localisation (T481, annotation pack of 2026-10-28, comparison rows C04-C10; policies 1.13.0). `localization_partial_min_fraction`:
        # DeepLoc 2.1's Fast model reads at most 1,022 residues (the first and last 511 of a longer protein), so a call that rests on
        # less than this fraction of the sequence (residues_read / length) is flagged `localization_partial_sequence` and the gene's
        # summary says what share it was made from (0.5: the card's; the comparison on Af293 found 26 of 27 PKS + NRPS proteins clipped, median share read 0.46).
        # `gpi_proxy_min_ppv`: the fewest positive predictive value the GPI proxy (SignalP Sec/SPI plus DeepLoc's membrane type "Lipid
        # anchor", `funsuite-heuristic:gpi-proxy-deeploc-lipid-anchor`) must have measured against Swiss-Prot Fungi's experimentally
        # evidenced GPI anchors (`tests/benchmark/gpi_proxy_calibration.py`, recorded in `resources/localization/gpi_proxy_calibration.json`)
        # for reconciliation to use it: below it, or with no measurement for the DeepLoc copy that made the rows, the proxy is recorded
        # on the gene and not used, and a secretion class that needs it is `gpi_not_assessed` (decision 58, U6; the card's 0.80).
        "localization_partial_min_fraction": 0.5,
        "gpi_proxy_min_ppv": 0.80,
        # T487 (annotation pack of 2026-10-28, comparison rows A21 and A16): the eggNOG-mapper summary reports the seed ortholog's
        # DIAMOND identity beside every KEGG-ortholog and P4 statistic (the Af293 statistics are best cases: the median seed
        # identity of its P4 KO rows is 1.0). The distribution is counted in the bands these edges cut (an identity below the first,
        # between each pair, at or above the last); the last edge is the self-hit identity of A21 (a reference or seed at or above
        # it is the protein's own entry in eggNOG's database or a near-identical copy). A report-only constant: it decides no row, role or level, and is in no cache key.
        "eggnog_seed_identity_edges": [0.30, 0.50, 0.70, 0.90, 0.99],
        # Reconciliation (T279, spec §6.2): the switches of the decision cards, each at the spec's behaviour until its card
        # is decided and then at the user's answer (decision 42: T340, T342); a switch is applied by reconciliation alone
        # (the rows are unchanged).
        # T340 (decision 42, option B): a MEROPS family from a hit whose unit coverage (t_coverage) is below this counts
        # at most E4, so it gives no role and no E2 (None: no floor, every best hit is a family at E3, as T273 built it).
        # The peptidase_family rows are unchanged; T282 calibrates the floor.
        "reconcile_merops_min_unit_coverage": 0.5,
        # T477 (annotation pack of 2026-10-28, comparison row B11): whether a MEROPS family that T340's floor caps at E4 still
        # names the gene's protein class (True: the class is chosen from it, as T340 built it; False: the capped row gives the
        # gene no class, so a gene whose only class source is a MEROPS family from a hit under the floor has none and is
        # unknown_conserved). The peptidase_family row and its level are unchanged.
        "reconcile_class_from_capped_rows": False,
        # T342 (decision 42, option A): P7 checks the TM count of TC family rows as well as subfamily rows, so a TC family
        # of a class that counts as transport, on a protein with no transmembrane segment, is a P7 conflict and gives no
        # transport role (False: the subfamily level only, spec P7 as T279 built it). The transporter_tc rows are unchanged.
        "reconcile_p7_family_level": True,
        # T485 (comparison row B16): with no transmembrane source run (neither DeepTMHMM2 nor Phobius), a TC family of a membrane
        # class counts at most E4 and the gene is flagged `tm_unchecked` (P7), because nothing could check it against a membrane
        # segment (False: P7 checks nothing then, as T279 built it). The transporter_tc rows are unchanged.
        "reconcile_p7_require_tm_source": True,
        # T522 (decision 61, the user's rule of 2026-10-29: "Transporters must be covered by TCDB AND contain transmembrane"): a gene gets the
        # role `transport` only when a TCDB call (a TC family or subfamily of a membrane transport class) covers it and a transmembrane
        # segment was found by a TM source that assessed the protein; with either half missing the protein keeps its class, gets no
        # transport role and carries the flag `transport_role_withheld` (False: a transport class or reference gives the role alone, as
        # before). The transporter_tc and tm_topology rows are unchanged.
        "reconcile_transport_requires_tcdb_and_tm": True,
        # T336 / T338: sources reconciliation reads (empty: every reference database and annotator, as built). Option B
        # of T336 would ignore the FunBGCs references ("FunBGCs"), of T338 the dbcan annotator ("dbcan").
        "reconcile_ignored_reference_databases": [],
        "reconcile_ignored_annotators": [],
        # T332: InterProScan members whose matches the class map does not read (empty: every member, spec §5 E3); option
        # C of the card would leave out PIRSF and PIRSR. No reconciliation rule reads an E-value.
        "reconcile_ignored_interproscan_members": [],
    },
    # How a run of InterProScan 6 is scheduled (T591), a constant of the code (see FIXED_SECTIONS): pure speed, never what a run finds,
    # so none of it is in the cache key (`interproscan_ingest` describe()) or a run record's reuse test. `--max-workers` is the run's CPUs
    # and `--cpus` the threads of ONE task (InterProScan 6's docs): 6.0.3.0 gives every process of the `dynamic` label `params.cpus` while its
    # local executor holds `--max-workers` CPUs, so `--cpus` = `--max-workers` made each HMMER member (Pfam, NCBIfam, PIRSF ... one
    # `hmmsearch --cpu N`, which uses one thread on an input of under 1,000 sequences: 97 to 117 % CPU in every trace) take the whole
    # executor and the members ran one after the other. `task_cpus`: the threads of a task. `threaded_processes`: the processes that do
    # use their threads (measured, Af293 trace of 2026-10-27 on a quiet host: DeepTMHMM2 730 to 830 % CPU of 10, MobiDB-lite 700 to 810 %), by
    # process name, in the run's own Nextflow config (`withName`, above the `dynamic` label's `params.cpus`); a number of 1 or more is
    # threads, a number below 1 a share of the run's CPUs (at least one thread): DeepTMHMM2 (label `mem_high`, 8 GB a task, so about two at
    # once in the executor's 24 GB) takes half of them. `sub_batch_size`: InterProScan's `--subBatchSize` (None: the pipeline's 500); 15 gave
    # identical results and a slower run (T591), and a set one is in the cache key.
    # `buffer_underflow_retries` (T726, the user's request of 2026-11-07): how many times a run of InterProScan that Nextflow stopped with
    # `ERROR ~ Buffer underflow.` is started again, in a new Nextflow session. Five members (CATH, MobiDB-lite, PRINTS, SUPERFAMILY, PANTHER)
    # call `splitFasta(by: batch_size, file: true)` on the same FASTA in one session, Nextflow gives identical calls one folder and one marker
    # file, writes the marker with `Files.newOutputStream` and reads it in a `try` that catches only `IOException`, so a marker read while
    # another member is still writing it ends the run (docs/bgc_annotate.md §12 item 14). 4 of the 368 curated Starships hit it, each finished
    # when run again: one more attempt is enough (the race is a few milliseconds wide), and it changes no result, so it is in no cache key.
    "interproscan_schedule": {
        "task_cpus": 1,
        "threaded_processes": {"RUN_DEEPTMHMM2_CPU": 0.5, "RUN_MOBIDBLITE": 2},
        "sub_batch_size": None,
        "buffer_underflow_retries": 1,
    },
    # BGC Annotate's eggNOG-mapper annotator (T271, decision 33, spec docs/bgc_annotate.md §18): the options of every
    # `emapper.py` run, a constant of the code (see FIXED_SECTIONS). Each is eggNOG-mapper 3.0.0-beta6's own default
    # (its `emapper.py` argument parser), written out so the record names it, except DIAMOND's block size and index
    # chunks: upstream picks those from the host's memory (block size 4 and 2 index chunks from 32 GB, 6 and 2 from 48 GB,
    # 8 and 1 from 96 GB, DIAMOND's own 2 and 4 below 32 GB), so they are fixed here and a run does not depend on the host,
    # and the three that T594 changed. T593 measured the block size and chunks on this host (Apple M5, 10 CPUs, 32 GB,
    # DIAMOND 2.1.24, the 21.6 G-letter eggNOG 7 database, `--sensitive --iterate`, query-indexed): the 4 index chunks of
    # DIAMOND's default rebuild the whole reference seed array 4 times per block and per seed shape for nothing, so one
    # chunk costs 2.6 times less CPU (7,110 against 18,365 CPU-s for 27 proteins; 7,025 for the 1,065 BGC proteins of Af293,
    # 9,136 for 5,000) at the same 5.5-8 GB of peak resident memory, and a larger block size only adds memory (5.4, 7.1 and
    # 8.2 GB at 4, 6 and 8 for a first pass) at the same CPU, so DIAMOND's 2.0 stays.
    # T594 (the user's decision of 2026-10-30: "Fungi DB + default sens"; "opt-in sensitive mode. DB must be only Fungi"):
    # the DIAMOND database is the Fungi-only one `funsuite setup --tools eggnog` derives from the installed eggNOG 7 database
    # (`database_scope` `fungi`: the proteins eggnog.db places under `database_taxid` 4751, Fungi, in eggnog.taxa.db), and
    # `--dmnd_sensmode` is DIAMOND's `default` (the ladder faster, fast, linclust-40, default), not eggNOG-mapper's `sensitive`:
    # 5.8 to 6.3 times and 2.2 to 2.7 times less CPU, about 18 minutes down to about a minute for a search (docs
    # §18 item 10). The cost, stated wherever the rows are: function transferred from a non-fungal ortholog is not found (1 of
    # 22 proteins of SSB000029.1 lost 9 KEGG orthologs and 24 GO terms, its best seed in the whole database being a
    # bacterium; Af293 lost none), and an E-value is that of the smaller database, so it is lower. `eggnog_mapper_sensitive`
    # is the opt-in (`funsuite bgc-annotate --eggnog-sensitive`, `bgc_annotate.eggnog_mapper.sensitive`, the launcher's box):
    # the search settings of T593 (`sensitive` with `--iterate`), still on the Fungi database. No path searches the whole
    # eggNOG 7 database. All of it is in the cache key; the one chunk of T593 is unchanged.
    "eggnog_mapper": {
        "mode": "diamond",
        "itype": "proteins",
        "tax_scope": "auto",
        "target_orthologs": "all",
        "donor_pool": "closest",
        "evalue": 0.001,
        "annot_evalue": 0.001,
        "dmnd_sensmode": "default",
        "dmnd_iterate": "yes",
        "dmnd_algo": "auto",
        "dmnd_block_size": 2.0,
        "dmnd_index_chunks": 1,
        "database_scope": "fungi",
        "database_taxid": 4751,
    },
    "eggnog_mapper_sensitive": {
        "dmnd_sensmode": "sensitive",
    },
    # BGC Annotate's KofamScan annotator (T492, spec docs/bgc_annotate.md §27): the options of every `exec_annotation` run, a
    # constant of the code (see FIXED_SECTIONS). KofamScan 1.3.0's own defaults, written out so the record names them: the
    # `detail-tsv` format (every hit with a score of at least 0, the ones that reach their KO's own threshold marked `*`), all
    # profiles of the KOfam release (no `.hal` list that leaves the prokaryote- or eukaryote-specific ones out), no E-value
    # cut-off (`-E`) and no threshold scale (`-T`). `report_unannotated` is off: a protein with no hit has no line.
    "kofamscan": {
        "format": "detail-tsv",
        "profiles": "all",
        "e_value": None,
        "threshold_scale": None,
        "hmmsearch_score_threshold": 0,
        "report_unannotated": False,
    },
    # BGC Annotate's dbCAN annotator (T272, spec docs/bgc_annotate.md §19): the options of every `run_dbcan
    # CAZyme_annotation` run, a constant of the code (see FIXED_SECTIONS). Each is run_dbcan 5.2.9's own default (its
    # `dbcan/parameter.py` click options), written out so the record names it: protein mode, the three methods (CAZy
    # DIAMOND, dbCAN HMM, dbCAN-sub HMM), DIAMOND's E-value, and the HMM i-Evalue and model coverage of the dbCAN and
    # dbCAN-sub searches. `min_methods_agree` is FunSuite's: how many of the three methods must name a CAZy family for a
    # `cazy_family` row, dbCAN's own recommendation of two tools (run_dbcan's MIN_TOOLS_FOR_RECOMMENDATION), applied to
    # each family where run_dbcan applies it to the whole protein.
    "dbcan": {
        "mode": "protein",
        "methods": ["diamond", "hmm", "dbCANsub"],
        "e_value_threshold": 1e-102,
        "e_value_threshold_dbcan": 1e-15,
        "coverage_threshold_dbcan": 0.35,
        "e_value_threshold_dbsub": 1e-15,
        "coverage_threshold_dbsub": 0.35,
        "min_methods_agree": 2,
    },
    # BGC Annotate's opt-in CUPP annotator (T339, spec docs/bgc_annotate.md §24): the options of every `cupp` run, a
    # constant of the code (see FIXED_SECTIONS). Each is the default `cupp --help` of the pinned 4.0.0 binary states (and
    # its readme's log echoes), written out so the record names it: --eratio, --posthreshold, --domainmin, --overlap,
    # --cratio, --cuppconfidence (the score under which upstream marks a group and its EC numbers not significant) and
    # --subfamilyconfidence; `output` TABS writes the table only (no annotated FASTA). No genomic mode, no experimental
    # groups, no profile mode.
    "cupp": {
        "eratio": 0.01,
        "posthreshold": 0.2,
        "domainmin": 16,
        "overlap": 0.4,
        "cratio": 0.5,
        "cuppconfidence": 5.0,
        "subfamilyconfidence": 3.0,
        "output": "TABS",
    },
    # Chemical Classification's CHAMOIS ChemOnt classes (the user's decision of 2026-11-08, "threshold limit for CHAMOIS ChemOnt class to Probability >= 0.9";
    # a constant of the code, see FIXED_SECTIONS: no flag and no config key). `min_probability`: a ChemOnt class counts as CHAMOIS' prediction for a BGC only at a
    # probability of at least this (`ChamoisPrediction.classes`, `probability_threshold`, the TSV column `chamois_classes`, the web). Upstream's own call is
    # `p > 0.5` (`chamois.POSITIVE_THRESHOLD`, not a FunSuite number); this floor sits above it, so every kept class is also upstream's call. The whole
    # probability matrix stays in the run's `chamois_predictions.hdf5` / `.json`, so a lower floor needs no new run of the tool.
    "chamois": {"min_probability": 0.9},
    # BGC Annotate's HIT-EC annotator (T471, spec docs/bgc_annotate.md §26): the constants of every `ec_predictor_hitec` run, a
    # constant of the code (see FIXED_SECTIONS). `max_tokens`: the model has 1,024 positions, the beginning-of-sequence token and
    # at most 1,023 residues (upstream's Demo.ipynb pads every input to 1,024); a longer protein is scored in windows of this many
    # residues, `stride` apart, the last anchored at the C-terminus (`funsuite-heuristic:hitec-windowing`). `batch_size`: the
    # windows scored together (a performance setting that can change a probability in the sixth digit, so it is in the cache key).
    "hitec": {
        "max_tokens": 1023,
        "stride": 512,
        "batch_size": 8,
    },
    # BGC Annotate's ConTP annotator (T540, spec docs/bgc_annotate.md §30): the constants of every `contp` run, a constant of the code (see
    # FIXED_SECTIONS). `max_residues`: a protein longer than this is `not_assessed` (never scored, never given a distance: ESM-2's attention
    # grows with the square of the length, ConTP's training sequences have at most 1,049 residues and the longest BGC transporters measured
    # on Af293 have 1,467; 2,000 is a ceiling of memory and of what the head was fitted on, provisional). `batch_tokens`: the padded residues
    # embedded together (a performance setting). `device`: `auto` is CUDA when present, else Apple's MPS, else the CPU, recorded in the run
    # record (the vote is the same on the CPU and the GPU: card T540, Outcome). `top_substrates` / `top_tc`: how many of each head's nearest
    # classes the driver keeps in the chunk's answer.
    "contp": {
        "max_residues": 2000,
        "batch_tokens": 6000,
        "device": "auto",
        "top_substrates": 5,
        "top_tc": 2,
    },
    # BGC Annotate's MEROPS annotator (T273, spec docs/bgc_annotate.md §20): the DIAMOND options of every search of the
    # MEROPS peptidase units, a constant of the code (see FIXED_SECTIONS): the card's `diamond blastp --sensitive --evalue
    # 1e-5 --max-target-seqs 5 --max-hsps 1` (MEROPS's own batch BLAST called an E-value of 1e-4 or less significant).
    "merops": {
        "sensitivity": "sensitive",
        "evalue": 1e-5,
        "max_target_seqs": 5,
        "max_hsps": 1,
    },
    # BGC Annotate's TCDB annotator (T274, spec docs/bgc_annotate.md §21): the DIAMOND options of every search of the TCDB
    # proteins, a constant of the code (see FIXED_SECTIONS): the card's `diamond blastp --more-sensitive --evalue 1e-5
    # --max-target-seqs 10 --max-hsps 1`. The thresholds of each TC level are in `bgc_annotate` above.
    "tcdb": {
        "sensitivity": "more-sensitive",
        "evalue": 1e-5,
        "max_target_seqs": 10,
        "max_hsps": 1,
    },
    # BGC Annotate's PHI-base annotator (T679, spec docs/bgc_annotate.md §32): the DIAMOND options of every search of a host-track partition of PHI-base 4.19,
    # a constant of the code (see FIXED_SECTIONS), T270's characterized-reference search: `diamond blastp --ultra-sensitive --evalue 1e-5 --max-target-seqs 25
    # --max-hsps 1 --query-cover 50 --subject-cover 50` (query_cover and subject_cover are percentages). The floors of the level hint are in `bgc_annotate` above.
    "phibase": {
        "sensitivity": "ultra-sensitive",
        "evalue": 1e-5,
        "max_target_seqs": 25,
        "max_hsps": 1,
        "query_cover": 50,
        "subject_cover": 50,
    },
    # BGC Annotate's effector annotator (T682, board decision 79, spec docs/bgc_annotate.md §32.12): the constants of every `effector_predict` run, a constant
    # of the code (see FIXED_SECTIONS). `fungal_mode` is EffectorP's own `-f` (its cytoplasmic ensemble trained on fungal effectors only): off, the mode its README
    # example and the authors' 3 % / 8 % false-positive rates of the paper (Sperschneider & Dodds 2022) describe; on, the cytoplasmic models drop the oomycete
    # effectors from training, a mode the paper states no rate for. In the cache key. The call threshold (0.5) is EffectorP's own constant, not an option here.
    "effectorp": {
        "fungal_mode": False,
    },
    # BGC Annotate's animal-track virulence classifier (T683, board decision 79, spec docs/bgc_annotate.md §32.13): the constants of every `funvfpred` run, a constant of the
    # code (see FIXED_SECTIONS), recorded in the run and in the cache key. `unirep_max_residues` is upstream's own (`extract_unirep_features` encodes `seq[:1024]`; AAC and DDE use
    # the whole protein) and is not an option; the forest has no decision threshold of its own (its call is the larger of the two class probabilities). `model` (T715, board
    # decision 81) is the forest every run answers with: `retrained`, the one FunSuite fits at setup from the MIT-licensed feature matrix of the FunVFPred repository, or `authors`,
    # the file the authors publish without a licence (kept installed; `funsuite funvfpred --model authors` asks for it); it is in the cache key together with the forest's sha256.
    # `training_overlap` declares, for T688's measurement 3, whether a protein is identical or close to a protein the forests were trained on (the strata and floors of T688's
    # measurement 2 for EffectorP: DIAMOND `--ultra-sensitive --evalue 1e-3 --max-target-seqs 5 --max-hsps 1`, identity in percent, coverage of both proteins (the smaller of the two) as a fraction);
    # it changes no answer, so it is not in the cache key (`bgc_annotate.funvfpred.options`).
    "funvfpred": {
        "unirep_max_residues": 1024,
        "model": "retrained",
        "training_overlap": {
            "near_min_identity": 95.0,
            "near_min_coverage": 0.90,
            "homologous_min_identity": 40.0,
            "homologous_min_coverage": 0.60,
            "evalue": 1e-3,
            "max_target_seqs": 5,
        },
    },
    # The Baktfold structure search (T287 split (a), spec in the card): the options of every `funsuite baktfold` run, upstream's defaults of Baktfold 0.4.0 written out (a run passes them
    # explicitly, so a later default of Baktfold cannot change what was measured): `proteins-predict --cpu --batch-size 1 --mask-threshold 25` (ProstT5 on the CPU, one protein a batch,
    # the 3Di residues under a ProstT5 confidence of 25 masked for the search) and `proteins-compare -e 1e-3 -s 9.5 --max-seqs 1000 --keep-tmp-files` (Foldseek's E-value limit, its
    # sensitivity and the hits a query may pass the prefilter with; every hit is kept in foldseek_results_*.tsv). Foldseek's `--max-seqs 25` loses the top hit of about half the
    # queries, which is why 1000 stays. A constant of the code (see FIXED_SECTIONS): the device is always the CPU and has no option.
    "baktfold": {
        "evalue": 1e-3,
        "sensitivity": 9.5,
        "max_seqs": 1000,
        "batch_size": 1,
        "mask_threshold": 25,
    },
    # BGC Annotate's opt-in `structure_search` annotator (T287 split (b), gate G4 decided by the user on 2026-11-12, setting "S1B"; `docs/bgc_annotate.md`): the label a Baktfold hit
    # gives a protein, a constant of the code (see FIXED_SECTIONS: no flag and no config key sets a number; only the annotator's switch and its scope are options). The hits are the
    # four Baktfold databases' (`databases`), at Foldseek's E-value limit (`evalue`), from `min_bits` bits, with `min_coverage` of the QUERY covered (of the TARGET for CATH, a domain
    # database), of ANY identity, except that a hit whose identity is under `guard_identity` needs `guard_bits` bits (the guard filters a hit BEFORE the best informative hit is picked); the
    # label is the informative units of the best such hit. `hits_per_regime`: per query and database the study kept the best 100 hits of identity under `regime_identity` and the best 100 at
    # or above it (a device of its memory, ported so that the rule is the measured one). `min_protein_length`: a protein under it is never searched (the study's floor, G4 item 6).
    # The record `resources/structure_search/label_calibration.json` holds the numbers this was chosen on, and a test keeps it equal to this section.
    "structure_search": {
        "databases": ["swissprot", "afdbclusters", "pdb", "cath"],
        "evalue": 1e-3,
        "min_bits": 150.0,
        "min_coverage": 0.3,
        "guard_identity": 0.15,
        "guard_bits": 250.0,
        "regime_identity": 0.30,
        "hits_per_regime": 100,
        "min_protein_length": 100,
        "level_hint": "E4",
        "scope": "all",
        "scopes": ["all", "dark"],
    },
    # The curated BGC reference tables of `funsuite setup --tools curated_bgc` (T596, board decision 68, `docs/data_dictionary.md` section 15), a constant of
    # the code (see FIXED_SECTIONS): the crosswalk between FunBGCs entries and MIBiG entries. A FunBGCs protein is searched with DIAMOND against the MIBiG
    # proteins (every hit: `--max-target-seqs 0`) and a hit counts at `crosswalk_min_identity` percent identity or more with both coverages
    # (`crosswalk_min_query_coverage`, `crosswalk_min_subject_coverage`, percent) of at least the value: the numbers the pack's assessment measured with
    # (docs/remediation/curated_pack_2026-10-30). The hits of two entries are matched one to one; their `shared_genes` are the matched proteins, at least
    # `crosswalk_min_shared_genes` for a row to exist. The relation: `same_locus` when the shared genes are at least `crosswalk_same_locus_min_fraction`
    # of BOTH entries' genes, `overlapping_locus` when at least `crosswalk_overlapping_min_fraction` of EITHER, else `partial_overlap`. Any change here
    # changes the tables (the manifest records them and the pre-flight asks for setup again).
    "curated_bgc": {
        "crosswalk_min_identity": 95.0,
        "crosswalk_min_query_coverage": 90.0,
        "crosswalk_min_subject_coverage": 90.0,
        "crosswalk_min_shared_genes": 1,
        "crosswalk_same_locus_min_fraction": 0.80,
        "crosswalk_overlapping_min_fraction": 0.50,
        # The compound structure table (T597): two structures are compared by the Tanimoto similarity of their Morgan fingerprints of this radius
        # and length (RDKit), the figure `compound_conflicts.tsv` records. The skeleton of a structure is the first block of its InChIKey.
        "compound_morgan_radius": 2,
        "compound_morgan_bits": 2048,
    },
    # BGC Annotate's curated-match decision (T600, board decisions 56 and 68, curated pack 2026-10-30, `bgc_annotate/curated_match.py`, spec
    # `docs/bgc_annotate.md` §31): what a BGC's match to a curated reference (an entry of MIBiG 5.0rc1, an entry of FunBGCs) may CLAIM, S1 to S4. A constant of
    # the code (see FIXED_SECTIONS: no flag, no config key), PROVISIONAL until T607 measures the labels under leave-own-species-out; `rule_version` moves with any
    # number or rule below (the version is on every record, so a record always says which rule made it).
    #   S1 `same_cluster`: the reference's organism is of the genome's strain or species (`s1_taxon_relations`, T437's R0-R2), the one-to-one matching covers
    #   `s1_min_reference_coverage` of the reference's genes at a mean identity of `s1_min_mean_identity`, no backbone gene and no tailoring gene (an
    #   unknown-role gene counts as tailoring, `missing_counts_as_tailoring`) of the reference is missing, and, over at least `curated_collinearity_min_pairs`
    #   positioned pairs (T599), the match keeps the gene order (|Kendall tau| of at least `s1_min_abs_tau`: the case FBGC00592 is for). A missing transporter or
    #   regulator does not cost the label (a missing backbone and a missing transporter do not mean the same: board decision 68).
    #   S2 `orthologous_cluster`: up to the same genus (`s2_taxon_relations`), `s2_min_reference_coverage`, a backbone identity (the smallest of the matched
    #   backbone genes, `backbone_identity`: `min` or `mean`) of `s2_min_backbone_identity`, no missing backbone gene and at most `s2_max_missing_tailoring`
    #   missing tailoring genes. `s2_claim` is what an S2 match may claim: `curated_analogue` (the reference compound replaces predictions, not claimed
    #   identical; board decision 68 D-C2) or `analog_of` (the reversion D-C2 names when T607 measures an S2 precision under 0.80).
    #   S3 `related_partial`: the backbone is matched and its identity reaches `s3_min_backbone_identity` or the one-to-one coverage reaches `s3_min_reference_coverage`
    #   (decision 56: "0.50 or more on either measure"; a missing backbone gene caps the label here): name, class and `analog_of` only.
    #   S4 `weak`: listed, nothing propagated: every other match, and every match to a reference of fewer than `min_reference_genes` genes (T479's
    #   `mibig_label_min_ref_genes`, read and never retyped) or one that pairs no backbone gene (a RiPP entry, MIBiG class `ribosomal`, whose backbone no pair reached is not judged on
    #   it, as T479 waives its core-gene check: T510, `backbone.ripp_exempt`).
    # A reference entry the curated table does not hold as `active` (retired, pending: D-C3) never decides a label. A taxon relation that is not assessed (no
    # NCBI taxid on the reference, or on the genome) is in neither relation list, so the label is at most S3. A reference that is a supercluster (the crosswalk shows a
    # FunBGCs entry overlapping at least `supercluster_min_mibig_partners` MIBiG entries, or an entry no MIBiG entry covers whose name joins several compounds)
    # is judged on the contiguous matched sub-span of its genes and its label is at most `supercluster_max_label`, EXCEPT (T750, `supercluster_split`) that an entry the crosswalk puts
    # over two or more MIBiG entries is cut along them: each part is the entry's genes that pair, through the BGC's genes, with ONE of those MIBiG entries, judged as its own reference with
    # no cap. The BGC-level rows list every S1-S3 record and the best `s4_listed_max` S4 records of a BGC (the rest are counted, never silently dropped).
    "curated_match": {
        "rule_version": "4",  # 4 (T750): a supercluster entry is cut along its MIBiG entries, each part uncapped. 3 (T737): the own-strain rule below. 2 (T510): a RiPP entry whose precursor no gene paired is not judged on its backbone (backbone.ripp_exempt), as T479 waives its core-gene check
        "s1_taxon_relations": ["R0", "R1", "R2"],
        "s1_min_reference_coverage": 0.90,
        "s1_min_mean_identity": 0.95,
        "s1_max_missing_backbone": 0,
        "s1_max_missing_tailoring": 0,
        "s1_min_abs_tau": 0.80,
        # T737 (the user's rule of 2026-11-07, board decision 83): an entry of the genome's OWN strain (`s1_own_strain_relations`) whose matched genes are near-identical (mean identity over the
        # matched pairs of that entry at least `s1_own_strain_min_mean_identity`: the paralog guard) is S1 whatever the coverage, the missing genes and the gene order. It keeps the two checks every
        # label from S1 to S3 needs (a reference of at least `mibig_label_min_ref_genes` genes; a matched backbone, unless `s1_own_strain_requires_backbone_hit` is turned off), and a supercluster
        # reference stays capped. An entry of another strain (R2 and beyond) is judged by the thresholds above and below only.
        "s1_own_strain_relations": ["R0", "R1"],
        "s1_own_strain_min_mean_identity": 0.95,
        "s1_own_strain_requires_backbone_hit": True,
        "s2_taxon_relations": ["R0", "R1", "R2", "R3"],
        "s2_min_reference_coverage": 0.80,
        "s2_min_backbone_identity": 0.80,
        "s2_max_missing_backbone": 0,
        "s2_max_missing_tailoring": 1,
        "s2_claim": "curated_analogue",
        "s3_min_backbone_identity": 0.50,
        "s3_min_reference_coverage": 0.50,
        "backbone_identity": "min",
        "missing_counts_as_tailoring": ["tailoring", "unknown"],
        "supercluster_min_mibig_partners": 2,
        "supercluster_max_label": "S3",
        # T750 (the user's rule of 2026-11-07, board decision 84): a supercluster FunBGCs entry that the crosswalk puts over two or more active MIBiG entries is split along them (True), each
        # part judged as its own reference by the rule above and the cap of `supercluster_max_label` kept for what cannot be split (an entry whose name joins compounds no MIBiG entry covers, and
        # the genes of an entry that none of its MIBiG entries pairs). False restores the T600 behaviour: the whole entry, judged on its sub-span, capped.
        "supercluster_split": True,
        "s4_listed_max": 3,
    },
    # The two-allele duplicated-core-gene test of the resistance submodule (R2 of T689, T692, board decision 79; `bgc_annotate/self_resistance.py`,
    # `docs/bgc_annotate.md` §33.7): a constant of the code (see FIXED_SECTIONS: no flag, no config key), PROVISIONAL until T696 measures it. `rule_version` moves
    # with any rule of the test. `min_outside_copies`: the fewest counted copies of a BUSCO marker that must lie outside every BGC of the assembly, beside the copy
    # inside a BGC, for a `self_resistance_candidate` (the card's "at least one further copy"); fewer gives a `bgc_colocation` row. `count_fragmented_matches`: whether a match
    # that BUSCO's own length rule calls fragmented (a protein shorter than the lower bound of `lengths_cutoff`: a split or truncated gene model) counts as a copy; BUSCO does not
    # count it as a duplicate, and neither does the test (False). The score cutoff is BUSCO's own `scores_cutoff` of the dataset, not a constant here.
    "self_resistance": {
        "rule_version": "1",
        "min_outside_copies": 1,
        "count_fragmented_matches": False,
        # T696 (board decision 79, 2026-11-05): the measurement behind each constant of the rule and each thing the rule does NOT do, in `resources/resistance/*.json`
        # (`bgc_annotate/resistance_calibration.py`, `docs/benchmarks/resistance_calibration.md`). MEASURED ON THREE EUROTIOMYCETES GENOMES (A. nidulans FGSC A4, A. terreus NIH2624, A. fumigatus
        # A1163) with antiSMASH alone as the detector; the panel is proposed and the rest waits. Nothing reads this mapping at run time; a test keeps it equal to the records.
        "calibration": {
            "min_outside_copies": {
                "value": 1,
                "measurements": ["2", "3"],
                "finding": "2 further copies cuts the background from 66 to 30 candidates and loses both measurable documented positives (fellutamide inpE, lovastatin HMGCR): kept at 1",
            },
            "count_fragmented_matches": {
                "value": False,
                "measurements": ["2", "3"],
                "finding": "counting fragmented matches adds the citreoviridin F1-ATPase beta (recall 2 of 5 to 3 of 5) and 9 background candidates (66 to 75): one case, kept as T692 set it; the PI may switch it",
            },
            "top_fraction_filter": {
                "applied": False,
                "measurements": ["2", "3"],
                "finding": "BUSCO's 85 % filter would leave 10 of 66 candidates and both measurable documented positives lost: a diverged second allele is what the test looks for, so it is not applied",
            },
            "lineage_set": {
                "value": "the class set of the genome's lineage (T691)",
                "measurements": ["6"],
                "finding": "ascomycota_odb12.2 gives the same number of candidates on A. nidulans (19 against 20) but only 5 genes in common: the set is a material choice; measured on one genome, the class set stands",
            },
            "family_suppression": {
                "built": False,
                "measurements": ["3"],
                "finding": "CYP51, SDH, HMG-CoA reductase and the transporter families are 24 % of the 66 candidates, not a majority: no family-level suppression is built",
            },
            "measured_on": "2026-11-05",
        },
    },
    # The join of Chemical Structure and BGC Annotate (T602, board decision 68 D-C1/D-C2, `curated_join.py`, `docs/pipeline_five_steps.md` §5.2): the structure of record of each BGC and the
    # benchmark of the prediction against the curated compounds. `rule_version` moves with any rule of the join (the basis of each label, the architecture check of the curated
    # modules); the benchmark's fingerprint is `TOOL_DEFAULTS["curated_bgc"]["compound_morgan_radius"]` / `["compound_morgan_bits"]` (one fingerprint for every structure comparison). A constant of
    # the code (see FIXED_SECTIONS: no flag, no config key).
    "curated_join": {
        "rule_version": "5",  # 5 (T617): and the curated re-assembly of a matched architecture, a ranked alternative (`curated_reassembly`); 4 (T618): and the methods that establish its structure and the drawing of it; 2 (T603): the join also records each curated compound's MIBiG classes and the MIBiG class of the S1/S2 donor; 3 (T604): and its curated bioactivities
    },
    # T604 (board decision 68 D-C6 A): Bioactivity & Properties shows MIBiG's curated bioactivities of each curated compound as observations beside its predicted properties and flags a predicted
    # activity that contradicts one. `contradiction_rules` is the whole mapping between a MIBiG bioactivity name and a Deep-PK endpoint, each rule
    # {"curated_name": <MIBiG name, case-insensitive>, "source": "deeppk", "endpoint": <Deep-PK endpoint name>, "expected_when_observed": [<predictions that agree with an observed activity>]}:
    # an observed activity whose endpoint is predicted outside the list contradicts it, a tested-and-absent one (observed false) whose endpoint is predicted inside it contradicts it. It is EMPTY:
    # MIBiG's names (Antibacterial, Antifungal, Cytotoxic, Antitumor, Immunosuppressive, Toxic ...) are activities against organisms or cells and Deep-PK's endpoints are pharmacokinetic and
    # organ-toxicity properties of a drug candidate in a human; no pair measures the same property, and FunSuite invents none. The PI adds a rule here when one is justified; `rule_version`
    # moves with it.
    "curated_bioactivity": {
        "rule_version": "1",
        "contradiction_rules": [],
    },
    # Gene Prediction (T546, board decision 65, the user's answers of 2026-10-29, `docs/gene_prediction.md`): opt-in, one
    # small genomic sequence per input file. `max_sequence_bp` is the longest sequence Gene Prediction accepts: 1.5 x the largest Starship,
    # SSB002339.1, 795,053 bp, in Starbase 0.4.0-pre, i.e. ceil(1.5 * 795,053) = ceil(1,192,579.5) = 1,192,580 bp (the user's rule
    # of 2026-10-29; no hard ceiling above it, `--max-sequence-bp` sets another limit and the report records the one used).
    # `policy_version` is the Gene Prediction policy version: every card that changes a number or a rule of Gene Prediction bumps it (1.1.0: T562's evidence sets;
    # 1.2.0: T551's intact-model gate and locus tags; 1.3.0: T563's MetaEuk search; 1.4.0: T564's host-genome models; 1.5.0: T555-T557's predictors; 1.6.0: T578's MetaEuk `--overlap 1`; 1.7.0: T558's miniprot alignments; 1.9.0: T580's lesion-call support fraction, 1.8.0 being T569's; 1.10.0: T581's two cases of the lesion flag; 1.13.0: T565's host-model curation, 1.11.0 and 1.12.0 being earlier cards; 1.14.0: T566's related-species projection; 1.15.0: T595's exact taxon-name lookup; 1.16.0: T567's Pfam domain scan; 1.17.0: T570's family-domain choice and uncurated starfish-family domains; 1.18.0: T628's Starship components; 1.19.0: T587's host check, an assembly is a host only if it is of the same species AND the same strain as the input; 1.20.0: T767's one support function, every kept gene's `support` is made by `rescue.assess` whatever stage kept it; 1.21.0: T783's gene flag `weak_gene_model`, no intact protein alignment, exactly one predictor and no host-genome model). A constant of the code for now (see FIXED_SECTIONS): `--max-sequence-bp` reads it, and
    # the Snakemake config key `gene_prediction.max_sequence_bp` (T552) is the one setting of the section (`SETTABLE_KEYS_OF_FIXED_SECTIONS`; the
    # rest stays a constant of the code, so the section stays in FIXED_SECTIONS). The default strategy's name is `gene_prediction.DEFAULT_STRATEGY`.
    #
    # T562 (policy 1.1.0): the protein evidence sets. `orthodb_stream_attempts` is how often the 39.2 GB OrthoDB archive is streamed again
    # when the connection breaks (a stream cannot resume; `--keep-source` stores the archive and resumes). `orthodb_min_free_bytes` is the
    # free space under which a build stops and deletes its part; `orthodb_free_space_margin_bytes` is the margin the check before a
    # download adds to the partition (8.27 GB) and the MetaEuk database (`metaeuk_database_bytes_estimate`, measured in T562 on the
    # built database). `metaeuk_createdb_options` are the options of `metaeuk createdb` over the light set and the partition.
    #
    # T551 (policy 1.2.0): `gate` is the intact-model gate (`gene_prediction/gate.py`, `docs/gene_prediction.md` §5), the user's approval of T544
    # (2026-10-29, options D1-D10 all A): the genetic code (table 1) and the start codons a complete model begins with (D5: ATG); the shortest
    # CDS intron in nt (D3: 20, the 0.5 % quantile of the 3,521 introns of truth set v3) and the splice classes an intron may have (D4: GT-AG,
    # GC-AG, AT-AC, read from the sequence); `keep_boundary_partial` (D2: a model cut by the end of the sequence is kept as a partial one,
    # flagged `boundary_partial`); `allow_ambiguity_codes` (D8: an IUPAC codon is allowed and flagged `ambiguous_residues`);
    # `transcripts_per_gene` (D1: one representative transcript per gene, the predictor's own first rank among the intact ones). Pseudogenes
    # and models with an internal stop are never kept (D10). `locus_tag` is the scheme of the genes' identity (D9): `<record id>_g<NNNNN>`, an
    # ordinal that grows by `step` in order of start position, written with at least `digits` digits; `keep_dots` is False only if a tool of
    # BGC Mining refuses a `.` in a locus tag (the fallback B of D9, which replaces the record id's dots by `_`; tested in
    # tests/test_gene_prediction_locus_tags_tools.py).
    #
    # T563 (policy 1.3.0): MetaEuk's search of the protein evidence. MetaEuk runs at its own defaults (T561 N5 A) except for the two options below:
    # `metaeuk_split_memory_limit` is `--split-memory-limit` (the search's default is all the memory of the host; measured 2026-10-29 on the full
    # database at `--threads 4`: 5G gives a peak of about 6.5 GB resident), and `metaeuk_min_intron_floor` is the smallest `--min-intron` the runner accepts
    # (15 is MetaEuk 7.bba0d80's own default; the homology pilot of 2026-10-26 found that `--min-intron 1` turns a lesion into a fake intron of up to
    # 14 nt in 90% of the RIP-type stops and 16-36% of the frameshifts, and a MetaEuk model is evidence, never a lesion caller). The intact-model gate's
    # own minimum intron (`gate.min_intron_nt`, 20 nt, spec section 5) judges the genes Gene Prediction keeps; MetaEuk's models are never genes. `metaeuk_peak_rss_limit_bytes` is the
    # memory the step may use (spec section 4: 16 GB or more): a run whose peak resident size, as the operating system reports it for MetaEuk's
    # processes, is above it fails and says so, and never lowers the evidence to fit.
    #
    # T578 (policy 1.6.0, the user's decision of 2026-10-30, option B): `metaeuk_allow_same_strand_overlaps` is `reduceredundancy --overlap 1` and
    # is ON. Without it MetaEuk leaves out of its predictions every representative that overlaps a better-E-value one on the same strand, and an
    # E-value tie (two E-values that underflow to 0) goes to the lower start, so on the first Starship searched (SSB000004.1) the 6-exon
    # prediction of bit score 2580 was dropped for a 4-exon one of 1890 and the EVM track lacked the best-supported locus. It is one reporting option of
    # `reduceredundancy`, not a search parameter: the calls and the groups are identical with and without it. EVM weighs overlapping chains of one
    # locus; MetaEuk's models are evidence, never genes. `False` is MetaEuk's default settings (T561 N5 A), as T563 built it: the runner then
    # accepts and records each suppressed representative.
    #
    # T564 (policy 1.4.0): `host_models` is the retrieval, placement, lift and gate of the host-genome models (`gene_prediction/host_step.py`,
    # `docs/gene_prediction.md` §5a; T561 N1, N2, the user's decisions of 2026-10-29). `min_identity` is the full-length identity at which the
    # input sequence is accepted on the host (truth set v3: 0.99; identical bases divided by the input's length, `gene_prediction/lift.py`).
    # `region_margin_bp` is the margin added each side of the placed span (or of the element's coordinates) when a window of the host contig is
    # fetched, so a host gene that the element's end cuts is read whole. `contig_max_bp` is the longest contig fetched whole for the placement of a
    # contig the input names (a longer one goes to the assembly route). `name_candidates_max` is how many assemblies of the organism a search by
    # name may try (each is a placement attempt, and a genome download when it is the assembly route).
    #
    # T555-T557 (policy 1.1.0 to 1.3.0 of the predictor branch; policy 1.5.0 once merged with T564's 1.4.0): the numbers the three predictor runners pass.
    # `vipsania` (T555) holds the two numbers a Vipsania run passes (`gene_prediction/vipsania.py`): `batch_size` (`-B`, mandatory on a CPU, whose automatic
    # batch size needs a GPU) and `context` (`-T`, the maximal chunk length: upstream's own default, 200,000, stated so that a run records it). The batch size is
    # 1, not benchmark v1's 4: Vipsania fills a batch with copies of its last chunk, so a sequence of up to 200 kb (one chunk) at `-B 4` is computed four times
    # (60 kb fragment of Af293: 474 s and 10.1 GB at -B 4, 94 s and 3.6 GB (3.4 GiB at the process) at -B 1, byte-identical GFF3, protein and coding files).
    # `helixer` (T556) holds the numbers a Helixer run passes (`gene_prediction/helixer.py`): `subsequence_length` (`--subsequence-length`: the fungi lineage's value in
    # `Helixer.py`, a multiple of the model's timestep width 9, which `--model-filepath` requires to be named), `batch_size` (`--batch-size`) and the four HelixerPost
    # parameters (`window_size`, `edge_threshold`, `peak_threshold`, `min_coding_length`), all Helixer's own defaults, stated so that a run records them.
    # `annevo` (T557) holds the numbers an ANNEVO run passes (`gene_prediction/annevo.py`): the `lineage` whose model is installed (`-l Fungi`), ANNEVO's own `batch_size`,
    # `min_intron_length`, `min_prot_length` and `genome_size_threshold` (`-s`) defaults, stated, and `max_workers`, the most data-loading workers a run starts
    # (`--num_workers` is `min(cpus, max_workers)`: each worker is a process that imports torch).
    # The policy version was 1.5.0 with T557 on top of T564's 1.4.0; T578 follows it as 1.6.0.
    #
    # T558 (policy 1.7.0): `miniprot` is the protein alignment of Gene Prediction (`gene_prediction/miniprot.py`, `docs/gene_prediction.md` §4.10). `outs`, `secondary_ratio`,
    # `max_secondary` and `outn` are `--outs`, `-p`, `-N` and `--outn` (the homology pilot of 2026-10-26: 80 of 80 mutated copies kept at 0.3 / 0.3 / 100 / 100, 25 to 36 of 80
    # at miniprot's defaults 0.99 / 0.7 / 30 / 1000); `max_intron_nt` is `-G` (MetaEuk's own `--max-intron`, 2.9 times the longest intron of truth set v3, 3,478 nt, and what `-I`
    # gives for every sequence Gene Prediction accepts). `intact_min_query_coverage` is the share of the reference protein an alignment without a frameshift or an in-frame stop must cover to
    # be an intact alignment (0.8, T561 N3). `lesion_min_organisms` and `lesion_window_nt` are the lesion call: flagged sites of at least 2 different organisms (NCBI taxon ids) within
    # 10 nt of one another on one strand (the card T558: 8.7% to 25.3% of single alignments of intact RefSeq genes carry a false frameshift or stop). The genetic code is the gate's.
    #
    # T580 (policy 1.9.0, the user's decision of 2026-10-30, option B): `lesion_min_fraction` is the share of the alignments of the strand whose span holds a lesion call (flagged or
    # not) that must flag it (0.5; PROVISIONAL until the held-out genomes of T441 calibrate it). On the first Starship (672 alignments of 42,385 + 966 references) the two-organism rule
    # confirmed 19 calls and 14 of them were flagged by 0% to 16% of the 45 to 506 alignments that cover them: at 0.5 five are kept. 0 gives the rule of T558 alone.
    #
    # T581 (policy 1.10.0, the user's decision of 2026-10-30, option B): the intact-model gate (`gate.py`, no number of its own) also flags `possible_truncation_at_lesion` a kept model whose
    # terminal stop codon is the site of a called in-frame stop and a kept model that holds a called frameshift inside its CDS, beside D6's lesion outside the CDS. No model is dropped,
    # no feature is added and the report text is unchanged.
    #
    # T569 (policy 1.11.0): starfish's six gene families in Gene Prediction (`gene_prediction/starfish_families.py`, `docs/gene_prediction.md` §4.10; T568 S1-S7).
    # `starfish_captain_link` holds the one number Gene Prediction owns: `min_overlap_bp`, the shortest overlap on a YR locus' strand with which a kept Gene Prediction model is that locus' gene
    # (1: any overlap, bedtools intersect's rule, which `starfish annotate -g` uses to put an existing gene's name on a YR model). The captain calls take
    # everything else from BGC Mining (`starfish.STARFISH_DEFAULT_SKETCH_MERGE_BP`, `STARFISH_FAMILY_HMMSEARCH_OPTIONS`, the parser's 0.001 family E-value), never retyped.
    #
    # T559 (policy 1.12.0; 1.11.0 is T569's): `combined` is the default strategy of Gene Prediction (`gene_prediction/strategies.py`, `docs/gene_prediction.md` §4.11) and `combined_evm` its EVM twin.
    # `combined.predictors` is the order the five ab initio predictors run in and their gene sets are handed to the consensus. `combined.tsebra` is TSEBRA v1.1.2.5's own `config/default.cfg`
    # (sha256 3ff8d0da... of the tag; read 2026-10-30, no value is FunSuite's): the hint-source weights `P`, `E`, `C`, `M`, `intron_support`, `stasto_support` and `e_1`..`e_4`; `hint_source` is the
    # `src=` of the hints written from miniprot's intact alignments (`P`: "protein hints that have a good spliced alignment score", TSEBRA's README); `filter_single_exon_genes` and `ignore_tx_phase`
    # are TSEBRA's two flags, off as upstream's. `combined.evm` is EVidenceModeler 2.1.0: `segment_size` / `overlap_size` its documented example values (`testing/runMe.sh`), `min_intron_length` the gate's, `weights`
    # T561 N6 (the user's answer of 2026-10-29): the ab initio weights are the gene-level precisions of benchmark v1 (Tiberius 0.394, ANNEVO 0.391, Vipsania 0.340, geneML 0.312, Helixer 0.191) and
    # `protein_weight` the highest of them for both protein tracks (EVM scores per base with the sum of the weights, so only the ratios matter). `combined.rescue` is T561 N3 (relaxed, 2026-10-29):
    # `min_reciprocal_overlap` 0.5 (two predictors agree when the in-frame coding bases they share are at least that share of each CDS), `min_agreeing_predictors` 2, `protein_support_min_overlap` 0.5 (an
    # intact miniprot alignment supports a model when it shares the reading frame and every intron inside the overlap and at least that share of the shorter CDS). The values 0.5 are the judgements
    # T561 names; nothing is tuned: benchmark v2 was removed.
    # T565 (policy 1.13.0, T561 N2): the host-model curation. `curation.source_order` is the precedence of the annotations a host model can come from (RefSeq > GenBank > a file the user gave); an
    # intact miniprot alignment *matches* a model when it shares the reading frame over at least `chain_match_min_overlap` (0.5, the judgement of `combined.rescue.protein_support_min_overlap`) of the shorter CDS
    # and its intron chain is exactly the model's; the protein evidence *favours the prediction* over an overlapping host model when at least `prediction_favoured_min_excess` (1: strictly more) more alignments match
    # the prediction's chain than the host model's. Nothing is tuned: benchmark v2 was removed.
    # T584 (decided 2026-10-30, option B, built by T559): a consensus model is displaced by an overlapping model of the pool that the preference rule ranks higher (supported, more support, longer CDS).
    #
    # T628 (policy 1.18.0, board decision 72): Gene Prediction always runs starfish's six families on every path (`gene_prediction/starfish_families.py`), records one `StarshipComponent` per family locus
    # (`gene_prediction/starship_components.py`: `intact`, `disrupted`, `truncated` or `remnant`, one ordered rule whose coverage floor is `TOOL_DEFAULTS["bgc_annotate"]["starship_min_domain_coverage"]`,
    # the one number Gene Prediction and BGC Annotate share) and the intact-model gate flags `lesion_in_intron` a kept gene that holds a called frameshift or stop inside one of its own introns.
    "gene_prediction": {
        "policy_version": "1.21.0",
        "starfish_captain_link": {"min_overlap_bp": 1},
        # T567 (policy 1.16.0), the Pfam domain scan of the DNA (decision 65; decision 67: per locus): the stop-to-stop six-frame segments of at least `min_segment_aa` residues are searched
        # against Pfam-A 38.2 with pyhmmer's hmmsearch at each family's gathering thresholds (`bit_cutoffs`), and the hits of one family on one strand merge into one domain locus when
        # they overlap or lie within `merge_gap_bp` (1,000 bp, measured in T568) of each other. No gene is made from a domain (T568 S4).
        "pfam": {"min_segment_aa": 30, "merge_gap_bp": 1000, "bit_cutoffs": "gathering"},
        # T570 (policy 1.17.0), the family-domain choice at the loci of starfish's families (decision 65, T568 S3; decision 67): `coverage_tolerance` is how far below the best domain coverage a
        # candidate may lie and still compete (0.05, the user's rule); `min_adopt_coverage` is the coverage a candidate needs to become a gene in a locus that has none (provisional: 0.50, the
        # card names none; a candidate below it leaves the locus empty and its domains are registered uncurated); the family HMMs are searched with `hmmsearch --max` semantics (no heuristic filter)
        # at a fixed Z and domZ (`z`) so that two proteins' coverages compare, and a domain counts when its independent E-value is at most `hmm_evalue` (starfish's own -E 0.001).
        # `repair_max_extension_nt` caps the in-frame extension of a repaired projection at each end (3,000 nt = 1,000 codons; the longest CDS of truth v3 is 14.5 kb); `max_listed_candidates` is how many candidates a choice record lists (the chosen and the kept model, then the best by the rule: a locus can have 60 repaired candidates; `candidates_total` says how many competed).
        "family_choice": {
            "coverage_tolerance": 0.05,
            "min_adopt_coverage": 0.5,
            "hmm_evalue": 0.001,
            "z": 1000,
            "repair_max_extension_nt": 3000,
            "max_listed_candidates": 12,
        },
        "max_sequence_bp": 1192580,
        "vipsania": {"batch_size": 1, "context": 200000},
        "helixer": {
            "subsequence_length": 21384,
            "batch_size": 32,
            "window_size": 100,
            "edge_threshold": 0.1,
            "peak_threshold": 0.8,
            "min_coding_length": 60,
        },
        "annevo": {
            "lineage": "Fungi",
            "batch_size": 32,
            "max_workers": 4,
            "min_intron_length": 20,
            "min_prot_length": 100,
            "genome_size_threshold": 100,
        },
        "orthodb_stream_attempts": 3,
        "orthodb_min_free_bytes": 2 * 1024**3,
        "orthodb_free_space_margin_bytes": 5 * 1024**3,
        "metaeuk_database_bytes_estimate": 10_000_000_000,  # measured 9,483,113,338 bytes (T562, 2026-10-29)
        "gate": {
            "transl_table": 1,
            "start_codons": ["ATG"],
            "min_intron_nt": 20,
            "splice_classes": ["GT-AG", "GC-AG", "AT-AC"],
            "keep_boundary_partial": True,
            "allow_ambiguity_codes": True,
            "transcripts_per_gene": 1,
        },
        "locus_tag": {"separator": "_g", "digits": 5, "step": 10, "keep_dots": True},
        "metaeuk_split_memory_limit": "5G",
        "metaeuk_min_intron_floor": 15,
        "metaeuk_peak_rss_limit_bytes": 16 * 1024**3,
        "metaeuk_allow_same_strand_overlaps": True,
        "miniprot": {
            "outs": 0.3,
            "secondary_ratio": 0.3,
            "max_secondary": 100,
            "outn": 100,
            "max_intron_nt": 10_000,
            "intact_min_query_coverage": 0.8,
            "lesion_min_organisms": 2,
            "lesion_window_nt": 10,
            "lesion_min_fraction": 0.5,
        },
        "host_models": {
            "min_identity": 0.99,
            "region_margin_bp": 10_000,
            "contig_max_bp": 30_000_000,
            "name_candidates_max": 3,
        },
        "combined": {
            "predictors": ["geneml", "tiberius", "vipsania", "helixer", "annevo"],
            "tsebra": {
                "version": "1.1.2.5",
                "commit": "c87ba3a82df40953d2a9bc19f770b676ad389949",
                "weights": {"P": 1, "E": 20, "C": 1, "M": 1},
                "intron_support": 1.0,
                "stasto_support": 2,
                "e_1": 0.1,
                "e_2": 0.5,
                "e_3": 0.05,
                "e_4": 0.18,
                "hint_source": "P",
                "filter_single_exon_genes": False,
                "ignore_tx_phase": False,
            },
            "evm": {
                "version": "2.1.0",
                "commit": "8eb4fec90f1c01c8e8f97ebb0e745bd9832634fa",
                "segment_size": 100_000,
                "overlap_size": 10_000,
                "weights": {"tiberius": 0.394, "annevo": 0.391, "vipsania": 0.340, "geneml": 0.312, "helixer": 0.191},
                "protein_weight": 0.394,
                "protein_sources": ["metaeuk_protAln", "miniprot_protAln"],
            },
            "rescue": {
                "min_reciprocal_overlap": 0.5,
                "min_agreeing_predictors": 2,
                "protein_support_min_overlap": 0.5,
            },
        },
        "curation": {
            "source_order": ["refseq", "genbank", "user_supplied"],
            "chain_match_min_overlap": 0.5,
            "prediction_favoured_min_excess": 1,
        },
        # T566 (policy 1.14.0), the related-species projection (T561 N8, N9): intact miniprot alignments of the proteins of related species adopted in the loci that are still empty.
        # `ncbi_max_assemblies` and `ncbi_levels` are the NCBI fallback, tried only when the OrthoDB partition holds no organism of the input's genus: at most 3 annotated assemblies, the
        # genus first, then the family. `adoption_order` is what the record says the rule is (the code ranks by exactly this tuple).
        "projection": {
            "ncbi_max_assemblies": 3,
            "ncbi_levels": ["genus", "family"],
            "adoption_order": ["closeness_rank", "identity_desc", "cds_length_desc", "start_asc"],
        },
    },
    # The minimum number of items a calibration statistic needs (T723, T460; board decision 83, the user's answer of 2026-11-07: "a calibration statistic needs at least 30 items, one number for every
    # stage, provisional, in one module"), a constant of the code (see FIXED_SECTIONS: no flag and no config key). Below `default` (or the stage's entry of `overrides`) a report cell prints "not assessed at
    # this depth", never a rate or an interval (`funsuite_bgc_np/minimum_n.py` is the one module that reads this). `stages` names the stages that read it (an unknown stage is an error, never a silent default);
    # `overrides` maps a stage to its own number, empty by decision: one number for every stage. PROVISIONAL (`curation_status`): the PI may want a smaller number for a truth set that is small by
    # construction or a larger one for a precision claim (a Wilson interval at n = 30 is about +-0.15 wide at 0.9).
    "calibration_min_n": {
        "version": "1",
        "curation_status": "provisional",
        "default": 30,
        "stages": ["ec_consensus", "virulence_floor"],
        "overrides": {},
    },
}

#: The sections of ``TOOL_DEFAULTS`` that are constants of the code: no ``config/config.yaml`` key, no ``funsuite``
#: flag and no adapter option reads them (nothing to set, by decision), so the tests that tie every section to a
#: config key and a flag leave them out. They are still recorded: in the Chemical Structure report (``routing``) and, for a web
#: job, in ``metadata["parameters"]`` (T235).
FIXED_SECTIONS: frozenset[str] = frozenset(
    {
        "structure_routing",
        "kcb_mibig5",
        "substrate_selection",
        "core_extent",
        "evidence_tier",
        "whole_starship_bgc",
        "fbgm_step0_evidence_only",
        "corefinder",
        "split_rule",
        "bgc_annotate",
        "interproscan_schedule",
        "eggnog_mapper",
        "eggnog_mapper_sensitive",
        "kofamscan",
        "dbcan",
        "cupp",
        "hitec",
        "contp",
        "chamois",
        "merops",
        "tcdb",
        "phibase",
        "effectorp",
        "funvfpred",
        "baktfold",
        "structure_search",
        "curated_bgc",
        "curated_match",
        "curated_join",
        "curated_bioactivity",
        "self_resistance",
        "gene_prediction",
        "calibration_min_n",
    }
)

#: The keys of a ``FIXED_SECTIONS`` section that a config key of the same name ALSO sets (T552): the section's other keys are constants of
#: the code, but these are the settings the Snakemake config states and the ``funsuite`` command reads from the table when the config leaves
#: them out. ``gene_prediction.max_sequence_bp`` is the one: the longest sequence Gene Prediction accepts (``--max-sequence-bp``, the rule's
#: ``gene_prediction.max_sequence_bp`` param, forwarded only when set, so the command's own default applies). The tests that keep the
#: config keys, the shipped configs and the table equal read this dictionary; a key listed here is in ``CONFIG_SECTION_KEYS`` of
#: ``workflow/rules/common.smk`` and in ``config/config.yaml``.
SETTABLE_KEYS_OF_FIXED_SECTIONS: dict[str, tuple[str, ...]] = {
    "gene_prediction": ("max_sequence_bp",),
}

# Wall-clock limit of one run of a tool or step on one sample, in minutes (T88). It flows the
# same way: `timeouts:` in config/config.yaml states these values, the rule scripts pass a set
# key as `--timeout-min` and stop the job past it, and each `funsuite` command takes its
# `--timeout-min` default from here. The limit covers every external program the command runs
# (`consolidation` covers the BiG-SCAPE, DIAMOND and CoreFinder runs made inside
# `funsuite consolidate`; `chemical_structure`/`chemical_classification`/`bioactivity_properties` the
# BGC-MAP, BGC-MAC + CHAMOIS and ADMET-AI runs made by `funsuite chemical-structure`/`chemical-classification`/`bioactivity-properties`;
# `bgc_annotate` every annotator run by `funsuite bgc-annotate`, T265; the keys are the steps' names, T250). Past it the program's whole process group
# is killed and the run fails naming the tool, the limit and this key. The values are hang
# guards, far above the slowest runs measured (antiSMASH, cassis.pl ~40 min per anchor
# upstream, BGC-MAC ~1 h and Chemical Structure ~1 h on a 30-BGC genome).
TOOL_TIMEOUTS_MIN: dict[str, int] = {
    "antismash": 2880,
    "fbgm": 1440,
    "funbgcex": 1440,
    # cassis.pl runs once per anchor: the limit covers every anchor of the sample.
    "icsbgc": 2880,
    "cassis": 2880,
    # The standalone genome-wide `funsuite interproscan` (T256; no pipeline run since decision 41, T316, where BGC
    # Annotate's run on the BGC proteins counts in "bgc_annotate"): about 8 h for the 1,248 proteins of Af293 chromosome 6 at --cpus 4
    # under amd64 emulation, two thirds of it in the deep-learning members, so 53 to 80 h for a whole fungal genome
    # of 8,000 to 14,000 proteins (docs/bgc_mining.md 2.1.2); its hang guard is a week.
    "interproscan": 10080,
    "smips": 1440,
    "starfish": 1440,
    "corefinder": 1440,
    "mibig_blast": 1440,
    "bigscape": 1440,
    "consolidation": 2880,
    "bgc_annotate": 1440,
    "chemical_structure": 1440,
    "chemical_classification": 1440,
    "bioactivity_properties": 1440,
    # The standalone `funsuite bgc-mac` / `bgc-map`, `funsuite admet-ai`, `funsuite chamois`,
    # `funsuite maspr`, `funsuite npclassifier`, `funsuite paras` and `funsuite deeploc2` commands (CHAMOIS
    # takes about a second for 31 regions: its limit is a hang guard; so is MASPR's, ~20 s on 36 queries
    # once ESM-2 is in the page cache, T190, NP-Classifier's, ~4 s for 75 SMILES, T191, PARAS's, ~15 s for
    # the 136 proteins of six antiSMASH regions, 10 A domains, T232, and DeepLoc 2.1's, T293), and `funsuite refhits`
    # (T270: DIAMOND against the four characterized-reference databases, seconds for a sample's BGC proteins).
    # `funsuite chemical-structure --engine maspr` runs its MASPR driver (and `--paras` its PARAS driver) under
    # `chemical_structure`, `funsuite chemical-classification` its NP-Classifier driver under `chemical_classification`.
    "bgc_mac_map": 1440,
    "admet_ai": 1440,
    "chamois": 1440,
    "maspr": 1440,
    "npclassifier": 1440,
    "paras": 1440,
    "deeploc2": 1440,
    "refhits": 1440,
    # `funsuite eggnog` (T271): eggNOG-mapper on a sample's BGC proteins or a FASTA; inside `funsuite bgc-annotate` (the
    # eggnog_mapper annotator) it runs under bgc_annotate.
    "eggnog": 1440,
    # `funsuite kofamscan` (T492): KofamScan on a sample's BGC proteins or a FASTA; inside `funsuite bgc-annotate` (the kofamscan
    # annotator) it runs under bgc_annotate.
    "kofamscan": 1440,
    # `funsuite cazy` (T272): run_dbcan on a sample's BGC proteins or a FASTA; inside `funsuite bgc-annotate` (the dbcan
    # annotator) it runs under bgc_annotate.
    "cazy": 1440,
    # `funsuite cupp` (T339): CUPP on a sample's BGC proteins or a FASTA; inside `funsuite bgc-annotate` (the opt-in cupp
    # annotator) it runs under bgc_annotate.
    "cupp": 1440,
    # `funsuite hitec` (T471): HIT-EC on a sample's BGC proteins or a FASTA; inside `funsuite bgc-annotate` (the ec_predictor_hitec
    # annotator) it runs under bgc_annotate.
    "hitec": 1440,
    # `funsuite contp` (T540): ConTP on a sample's BGC proteins or a FASTA; inside `funsuite bgc-annotate` (the contp annotator) it runs under
    # bgc_annotate.
    "contp": 1440,
    # `funsuite merops` (T273): DIAMOND against the MEROPS peptidase units on a sample's BGC proteins or a FASTA; inside
    # `funsuite bgc-annotate` (the merops annotator) it runs under bgc_annotate.
    "merops": 1440,
    # `funsuite tcdb` (T274): DIAMOND against the TCDB proteins on a sample's BGC proteins or a FASTA; inside `funsuite
    # bgc-annotate` (the tcdb annotator) it runs under bgc_annotate.
    "tcdb": 1440,
    # `funsuite phibase` (T679): DIAMOND against the PHI-base host-track partitions on a sample's BGC proteins or a FASTA; inside `funsuite bgc-annotate` (the
    # phibase annotator) it runs under bgc_annotate.
    "phibase": 1440,
    # `funsuite effectorp` (T682): EffectorP 3.0 on a sample's BGC proteins or a FASTA; inside `funsuite bgc-annotate` (the effector_predict annotator) it runs under
    # bgc_annotate.
    "effectorp": 1440,
    # `funsuite funvfpred` (T683): FunVFPred's random forest and TAPE's UniRep embedding on a sample's BGC proteins or a FASTA (about 7 ms a residue on one CPU); inside `funsuite bgc-annotate`
    # (the funvfpred annotator) it runs under bgc_annotate.
    "funvfpred": 1440,
    # `funsuite baktfold` (T287 split (a)): ProstT5 on the CPU (7.1 ms a residue on 8 threads) and Foldseek against the four structure databases (0.46 s a query) on a sample's BGC proteins or a
    # FASTA; both processes share the limit. The dark proteins of the 368 Starships (4,997 representatives, 1.15 M residues) were projected at 2.3 to 2.5 h with two jobs of four threads; the study's 9,523 proteins took 4.2 h of ProstT5 and 36 min of search.
    "baktfold": 1440,
    # Gene Prediction (T549, board decision 65): `gene_prediction` bounds each predictor run of `funsuite gene-prediction`
    # (geneML 14 s on a 60 kb fragment here, 23 s on 6 kb: the limit is a hang guard); `geneml` and `tiberius` bound the standalone `funsuite geneml` and `funsuite tiberius` (Tiberius takes 10-40 s on 6-60 kb here).
    "gene_prediction": 1440,
    "geneml": 1440,
    "tiberius": 1440,
    # `vipsania` (T555) is the slowest predictor of Gene Prediction (about 9 min on a 60 kb fragment, 2,777 CPU-s/Mb in benchmark v1).
    "vipsania": 1440,
    # `helixer` (T556): Helixer v0.3.7 and HelixerPost on a CPU, about 30 s for a 60 kb fragment, the quickest predictor of Gene Prediction.
    "helixer": 1440,
    # `annevo` (T557): ANNEVO v2.3.2 on a CPU, about 20 s for a 60 kb fragment.
    "annevo": 1440,
    # `funsuite metaeuk` (T563): MetaEuk 7.bba0d80 on one sequence against the full evidence database (about 14 minutes for 100 kb at 4 threads, 5G
    # split memory, T562); the limit is a hang guard.
    "metaeuk": 1440,
    # `funsuite miniprot` (T558): miniprot 0.18 on one sequence against the light set and the OrthoDB proteins MetaEuk selected (seconds to minutes; 3 s for a 20 kb
    # Starship with 43,351 proteins); the limit is a hang guard.
    "miniprot": 1440,
}

# Short probes (a `--version`, a module lookup in another interpreter, `conda env list`), health
# checks and installation commands (a clone, an archive extraction, an image pull, a conda
# environment build) are not tool runs: they get these fixed limits, in seconds. A health check
# (`check_tool_health` evaluated in a tool's environment, T117) imports the package and starts
# each binary's `--version`, so it gets a longer limit than one probe.
PROBE_TIMEOUT_S = 120
HEALTH_CHECK_TIMEOUT_S = 600
INSTALL_TIMEOUT_S = 6 * 3600


# ---------------------------------------------------------------------------------------------
# CPU counts (T100, decision 17): no arbitrary per-tool thread number. Every `--cpus` /
# `--threads` default, a web job's default, a Snakemake rule's `threads` (through
# `workflow.cores`) and every library signature that takes `None` resolve to the CPUs this
# process may use; an explicit value always wins and is never raised or lowered.
# ---------------------------------------------------------------------------------------------

#: Where cgroup CPU limits are read (a parameter of :func:`available_cpus` for tests).
CGROUP_ROOT = Path("/sys/fs/cgroup")

#: Library thread pools that follow a job's allocation (see :func:`thread_environment`).
THREAD_ENV_VARS = (
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)


def _cgroup_cpu_quota(
    cgroup_root: Path | None = None, proc_cgroup: Path = Path("/proc/self/cgroup")
) -> float | None:
    """The smallest CPU quota (in CPUs) that a cgroup limits this process to, or ``None``.

    cgroup v2: ``cpu.max`` (``<quota> <period>``, or ``max <period>`` for no limit) of the
    process's own cgroup (the ``0::<path>`` line of ``/proc/self/cgroup``) and of every parent up
    to ``cgroup_root``; inside a container the namespace root is the container's own cgroup.
    cgroup v1: ``cpu/cpu.cfs_quota_us`` over ``cpu.cfs_period_us`` (``-1``: no limit). Anything
    unreadable means "no limit known", never an error.
    """
    cgroup_root = CGROUP_ROOT if cgroup_root is None else cgroup_root
    quotas: list[float] = []
    relative = ""
    try:
        for line in proc_cgroup.read_text(encoding="utf-8").splitlines():
            if line.startswith("0::"):
                relative = line[3:].strip().strip("/")
    except OSError:
        pass
    directory = cgroup_root / relative
    while True:
        try:
            quota, period = (directory / "cpu.max").read_text(encoding="utf-8").split()[:2]
            if quota != "max" and int(period) > 0:
                quotas.append(int(quota) / int(period))
        except (OSError, ValueError):
            pass
        if directory == cgroup_root or cgroup_root not in directory.parents:
            break
        directory = directory.parent
    try:
        quota_us = int((cgroup_root / "cpu" / "cpu.cfs_quota_us").read_text(encoding="utf-8"))
        period_us = int((cgroup_root / "cpu" / "cpu.cfs_period_us").read_text(encoding="utf-8"))
        if quota_us > 0 and period_us > 0:
            quotas.append(quota_us / period_us)
    except (OSError, ValueError):
        pass
    return min(quotas) if quotas else None


def available_cpus() -> int:
    """The number of CPUs this process may use, at least 1: the one definition of "all cores".

    ``os.sched_getaffinity(0)`` where the platform has it (Linux: ``taskset``, cpusets, a
    scheduler's binding), else ``os.cpu_count()``; lowered by a cgroup CPU quota when one is set
    (a container's ``--cpus``, a systemd slice). Python 3.10 has no ``os.process_cpu_count()``.
    """
    try:
        count = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        count = os.cpu_count() or 1
    quota = _cgroup_cpu_quota()
    if quota is not None:
        count = min(count, math.ceil(quota))
    return max(1, count)


def resolve_cpus(value: int | None = None) -> int:
    """``value`` as a CPU count: ``None`` means every available CPU, anything else must be a
    positive whole number and is returned unchanged (an explicit request always wins)."""
    if value is None:
        return available_cpus()
    if isinstance(value, bool) or int(value) != value or int(value) < 1:
        raise ValueError(f"a CPU/thread count must be a positive integer, got {value!r}")
    return int(value)


def thread_environment(threads: int | None = None, base: Mapping[str, str] | None = None) -> dict[str, str]:
    """``base`` (default: this process's environment) with every library thread pool set to the
    job's allocation: OpenMP, MKL, OpenBLAS, Accelerate and NumExpr, which is what torch, numpy
    and RDKit read when they load. They follow ``threads`` (``None``: every available CPU) instead
    of being left at a library default below or above it."""
    env = dict(os.environ if base is None else base)
    count = str(resolve_cpus(threads))
    for name in THREAD_ENV_VARS:
        env[name] = count
    return env
