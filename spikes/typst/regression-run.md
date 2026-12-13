| Test | Result | Detail |
| --- | --- | --- |
| `test_parallel_column_geometry.TestParallelColumnGeometry.test_a_paragraph_break_stays_in_its_column` | fail | AssertionError: \OSKeepSep is not defined in the preamble |
| `test_parallel_column_geometry.TestParallelColumnGeometry.test_a_rubric_entered_in_vertical_mode_is_not_split` | not portable | shim.NotPortable: the test splices its own TeX into the stylesheet's output |
| `test_parallel_column_geometry.TestParallelColumnGeometry.test_a_rubric_opening_a_pstart_starts_on_the_same_row_in_both_columns` | fail | AssertionError: \OSInstructionBlock is not defined in the preamble |
| `test_parallel_column_geometry.TestParallelColumnGeometry.test_the_measurement_would_notice` | not portable | shim.NotPortable: the test writes or edits TeX itself |
| `test_parallel_column_geometry.TestParallelColumnGeometry.test_the_measurement_would_notice_a_rubric_pushed_down` | fail | AssertionError: \OSInstructionBlock is not defined in the preamble |
| `test_parallel_column_geometry.TestParallelColumnGeometry.test_the_measurement_would_notice_a_split_rubric` | not portable | shim.NotPortable: the test splices its own TeX into the stylesheet's output |
| `test_parallel_column_geometry.TestParallelColumnGeometry.test_two_adjacent_rubrics_stay_in_their_column` | fail | AssertionError: \OSInstructionBlock is not defined in the preamble |
| `test_pdf_column_marks.ColumnMarkRenderingTest.test_a_chapter_mark_does_not_move_a_continuation_to_the_other_column` | pass |  |
| `test_single_stream_mark_geometry.TestSingleStreamMarkGeometry.test_chapter_marks_preserve_every_word_and_its_line_geometry` | pass |  |
| `test_single_stream_mark_geometry.TestSingleStreamMarkGeometry.test_collected_marks_still_reach_the_running_head` | fail | AssertionError: 'Chapter' not found in ['word0', 'word1', 'word2', 'word3', 'word4', 'word5', 'word6', 'word7', 'word8', 'word9', 'word10', 'word11', 'word12', 'word13', 'word14', 'word15', 'word16', 'word17', 'word18', 'word19', 'word20',  |
| `test_facing_pages_geometry.TestFacingPagesGeometry.test_a_block_starts_level_on_both_pages_after_a_longer_one` | pass |  |
| `test_facing_pages_geometry.TestFacingPagesGeometry.test_a_heading_opens_its_text_on_both_pages` | pass |  |
| `test_facing_pages_geometry.TestFacingPagesGeometry.test_each_page_of_a_spread_heads_its_own_text` | pass |  |
| `test_facing_pages_geometry.TestFacingPagesGeometry.test_the_blank_page_before_a_spread_is_wholly_blank` | pass |  |
| `test_facing_pages_geometry.TestFacingPagesGeometry.test_the_left_text_is_on_a_verso_and_the_right_on_the_facing_recto` | pass |  |
| `test_facing_pages_geometry.TestFacingPagesHebrewLineNumbers.test_a_hebrew_versos_line_numbers_are_in_its_outer_margin` | pass |  |
| `test_line_number_geometry.TestLineNumberGeometry.test_both_columns_restart_their_numbering_on_every_page` | not portable | shim.NotPortable: the test splices its own TeX into the stylesheet's output |
| `test_line_number_geometry.TestLineNumberGeometry.test_numbers_and_columns_survive_a_right_to_left_language_switch` | not portable | shim.NotPortable: the test splices its own TeX into the stylesheet's output |
| `test_line_number_geometry.TestLineNumberGeometry.test_numbers_sit_outside_both_columns` | not portable | shim.NotPortable: the test splices its own TeX into the stylesheet's output |
| `test_line_number_geometry.TestLineNumberGeometry.test_the_measurement_would_notice_a_column_that_never_resets` | not portable | shim.NotPortable: the test splices its own TeX into the stylesheet's output |
| `test_line_number_geometry.TestLineNumberGeometry.test_the_measurement_would_notice_a_number_inside_the_column` | not portable | shim.NotPortable: the test splices its own TeX into the stylesheet's output |
| `test_line_number_geometry.TestLineNumberGeometry.test_the_simulation_breaks_the_unpatched_boxes` | not portable | shim.NotPortable: the test splices its own TeX into the stylesheet's output |
| `test_interleaved_geometry.TestInterleavedLineNumbers.test_a_single_hebrew_text_numbers_in_the_margin_too` | pass |  |
| `test_interleaved_geometry.TestInterleavedLineNumbers.test_both_numbers_every_line_in_one_series` | pass |  |
| `test_interleaved_geometry.TestInterleavedLineNumbers.test_by_default_only_the_primary_text_is_numbered` | pass |  |
| `test_interleaved_geometry.TestInterleavedLineNumbers.test_numbers_share_one_margin_outside_both_texts` | pass |  |
| `test_interleaved_geometry.TestInterleavedLineNumbers.test_the_measurement_would_notice_a_number_over_the_hebrew` | fail | AssertionError: AssertionError not raised |
| `test_interleaved_geometry.TestInterleavedLineNumbers.test_the_measurement_would_notice_a_single_hebrew_text_numbered_over_its_words` | fail | AssertionError: AssertionError not raised |
| `test_interleaved_geometry.TestInterleavedLineNumbers.test_the_measurement_would_notice_numbering_restarting_mid_page` | fail | AssertionError: AssertionError not raised |
| `test_interleaved_geometry.TestInterleavedLineNumbers.test_the_translation_is_indented_on_both_sides` | pass |  |
| `test_hidden_line_number_notes_geometry.TestHiddenLineNumberNotes.test_notes_print_in_reading_order_across_columns` | pass |  |
| `test_keep_together_geometry.TestColumnHeadingStaysInItsColumn.test_every_word_of_the_heading_is_in_the_right_column` | pass |  |
| `test_keep_together_geometry.TestColumnHeadingStaysInItsColumn.test_the_heading_runs_to_several_lines` | pass |  |
| `test_keep_together_geometry.TestFacingPages.test_every_word_is_set` | pass |  |
| `test_keep_together_geometry.TestFacingPages.test_no_orphans` | pass |  |
| `test_keep_together_geometry.TestFacingPages.test_no_split_headings` | pass |  |
| `test_keep_together_geometry.TestFacingPages.test_no_stranded_headings` | pass |  |
| `test_keep_together_geometry.TestFacingPages.test_no_stranded_rubrics` | pass |  |
| `test_keep_together_geometry.TestFacingPages.test_no_widows` | pass |  |
| `test_keep_together_geometry.TestFacingPages.test_the_rubrics_stand_on_lines_of_their_own` | error | IndexError: list index out of range |
| `test_keep_together_geometry.TestFacingPages.test_the_sweep_reaches_a_page_edge` | fail | AssertionError: False is not true : [] |
| `test_keep_together_geometry.TestPairsColumnHeadings.test_every_word_is_set` | pass |  |
| `test_keep_together_geometry.TestPairsColumnHeadings.test_no_orphans` | pass |  |
| `test_keep_together_geometry.TestPairsColumnHeadings.test_no_split_headings` | pass |  |
| `test_keep_together_geometry.TestPairsColumnHeadings.test_no_stranded_headings` | pass |  |
| `test_keep_together_geometry.TestPairsColumnHeadings.test_no_stranded_rubrics` | pass |  |
| `test_keep_together_geometry.TestPairsColumnHeadings.test_no_widows` | pass |  |
| `test_keep_together_geometry.TestPairsColumnHeadings.test_the_rubrics_stand_on_lines_of_their_own` | error | IndexError: list index out of range |
| `test_keep_together_geometry.TestPairsColumnHeadings.test_the_sweep_reaches_a_page_edge` | fail | AssertionError: False is not true : [] |
| `test_keep_together_geometry.TestPairsSpanningHeadings.test_every_word_is_set` | pass |  |
| `test_keep_together_geometry.TestPairsSpanningHeadings.test_no_orphans` | pass |  |
| `test_keep_together_geometry.TestPairsSpanningHeadings.test_no_split_headings` | pass |  |
| `test_keep_together_geometry.TestPairsSpanningHeadings.test_no_stranded_headings` | pass |  |
| `test_keep_together_geometry.TestPairsSpanningHeadings.test_no_stranded_rubrics` | pass |  |
| `test_keep_together_geometry.TestPairsSpanningHeadings.test_no_widows` | pass |  |
| `test_keep_together_geometry.TestPairsSpanningHeadings.test_the_rubrics_stand_on_lines_of_their_own` | error | IndexError: list index out of range |
| `test_keep_together_geometry.TestPairsSpanningHeadings.test_the_sweep_reaches_a_page_edge` | fail | AssertionError: False is not true : [] |
| `test_keep_together_geometry.TestPairsSpanningHeadings.test_the_titles_are_set_in_hebrew` | fail | AssertionError: '\\begin{hebrew}\\par\\OSApplyKeep\\vskip0.5\\baselineskip\\relax\\noindent \\OSheadA{' not found in '%TYPST-SHIM\n{"xml": "<?xml version=\\"1.0\\" encoding=\\"UTF-8\\"?>\\n<tei:TEI xmlns:tei=\\"http://www.tei-c.org/ns/1.0\\ |
| `test_keep_together_geometry.TestSingleStream.test_every_word_is_set` | pass |  |
| `test_keep_together_geometry.TestSingleStream.test_no_orphans` | pass |  |
| `test_keep_together_geometry.TestSingleStream.test_no_split_headings` | pass |  |
| `test_keep_together_geometry.TestSingleStream.test_no_stranded_headings` | pass |  |
| `test_keep_together_geometry.TestSingleStream.test_no_stranded_rubrics` | pass |  |
| `test_keep_together_geometry.TestSingleStream.test_no_widows` | pass |  |
| `test_keep_together_geometry.TestSingleStream.test_the_rubrics_stand_on_lines_of_their_own` | error | IndexError: list index out of range |
| `test_keep_together_geometry.TestSingleStream.test_the_sweep_reaches_a_page_edge` | fail | AssertionError: False is not true : [] |
| `test_keep_together_geometry.TestStandaloneRoleBeforeColumns.test_role_stays_with_the_next_prayer_without_moving_inline_text` | fail | AssertionError: [] is not true : The unprotected control must reach a page edge |
| `test_unpaired_heading_geometry.UnpairedHeadingGeometryTests.test_heading_stays_with_first_verse_across_language_and_column_boundaries` | pass |  |
| `test_silent_fragment_rubric_geometry.TestSilentFragmentRubricGeometry.test_every_role_stays_with_its_following_parallel_row` | pass |  |
| `test_silent_fragment_rubric_geometry.TestSilentFragmentRubricStructure.test_unpaired_marker_does_not_open_a_numbered_paragraph` | error | IndexError: list index out of range |
| `test_export_boundary_geometry.TestExportBoundaryGeometry.test_conditional_closing_bracket_preserves_word_space_and_prefix_join` | pass |  |
| `test_export_boundary_geometry.TestExportBoundaryGeometry.test_conditional_rubric_separates_the_opening_bracket` | pass |  |
| `test_export_boundary_geometry.TestExportBoundaryGeometry.test_fullwidth_heading_clears_the_previous_cross_language_rubric` | pass |  |
| `test_export_boundary_geometry.TestExportBoundaryGeometry.test_wrapped_english_footnote_keeps_ltr_last_line_in_hebrew_book` | pass |  |
| `test_cross_language_rubric_geometry.TestCrossLanguageRubricGeometry.test_own_language_scope_closes_before_following_hebrew_paragraph` | error | IndexError: list index out of range |
| `test_cross_language_rubric_geometry.TestCrossLanguageRubricGeometry.test_wrapped_english_rubric_keeps_ltr_last_line_in_hebrew_stream` | pass |  |
| `test_hebrew_script_stream.TestHebrewScriptStream.test_aramaic_script_controls_column_environment` | pass |  |
| `test_toc_direction_geometry.TocDirectionGeometryTest.test_hebrew_entry_has_ltr_page_number_and_right_hand_page_column` | error | StopIteration |
| `test_unpaired_passage_geometry.TestUnpairedPassageGeometry.test_the_columns_resume_after_it` | pass |  |
| `test_unpaired_passage_geometry.TestUnpairedPassageGeometry.test_the_lone_passage_is_wider_than_a_column` | pass |  |
| `test_unpaired_passage_geometry.TestUnpairedPassageGeometry.test_the_note_is_set_once` | pass |  |
| `test_scan_link_geometry.TestScanLinkGeometry.test_a_hebrew_text_has_its_links_in_the_margin` | pass |  |
| `test_scan_link_geometry.TestScanLinkGeometry.test_a_margin_link_is_beside_its_line` | pass |  |
| `test_scan_link_geometry.TestScanLinkGeometry.test_an_inline_link_is_in_the_line` | pass |  |
| `test_scan_link_geometry.TestScanLinkGeometry.test_buffered_paragraphs_use_the_margin_of_their_shipped_page` | pass |  |
| `test_scan_link_geometry.TestScanLinkGeometry.test_inline_hebrew_link_hitboxes_cover_the_visible_arrows` | pass |  |
| `test_scan_link_geometry.TestScanLinkGeometry.test_paired_columns_have_their_links_on_their_outer_sides` | pass |  |
| `test_scan_link_geometry.TestScanLinkGeometry.test_the_symbol_is_in_the_font` | pass |  |
| `test_scan_link_placement.TestScanLinkPlacement.test_crowded_markers_fail_before_leaving_nearby_text_rows` | pass |  |
| `test_scan_link_placement.TestScanLinkPlacement.test_insufficient_margin_fails_instead_of_clipping` | pass |  |
| `test_scan_link_placement.TestScanLinkPlacement.test_last_baseline_keeps_a_symbol_with_descender` | pass |  |
| `test_scan_link_placement.TestScanLinkPlacement.test_narrow_margin_uses_another_row` | pass |  |
| `test_scan_link_placement.TestScanLinkPlacement.test_nearby_baselines_and_crowding_do_not_overlap` | pass |  |
| `test_scan_link_placement.TestScanLinkPlacement.test_physical_pages_and_opposite_margins_are_independent` | pass |  |
| `test_scan_link_placement.TestScanLinkPlacement.test_same_line_links_use_distinct_bounded_lanes` | pass |  |
| `test_scan_link_placement.TestScanLinkPlacement.test_unknown_first_pass_does_not_reserve_a_lane` | pass |  |
| `test_pdf_page_anchors.PageAnchorPdfTests.test_a_parallel_paragraphs_page_anchor_follows_its_first_line` | fail | AssertionError: 0 != 60 |
| `test_pdf_page_anchors.PageAnchorPdfTests.test_page_link_targets_the_passage_not_the_previous_heading` | pass |  |
| `test_pdf_page_anchors.PageAnchorPdfTests.test_repeated_folios_have_unique_physical_destinations_and_working_links` | fail | 'page.4' |
| `test_pdf_page_anchors.PageAnchorPdfTests.test_rtl_page_reference_displays_digits_in_reading_order` | fail | AssertionError: Regex didn't match: 'זייטע\\s*35\\s*דא' not found in '.דא 1 זייטע תחילה.\n               סיום.\n\x0c' |
| `test_pdf_page_anchors.PageAnchorPreambleTests.test_page_destinations_use_the_independent_counter` | fail | AssertionError: '\\hypersetup{hypertexnames=false}' not found in '%TYPST-SHIM\n{"xml": "<tei:TEI xmlns:tei=\\"http://www.tei-c.org/ns/1.0\\"\\n    xmlns:p=\\"http://jewishliturgy.org/ns/processing\\" xml:lang=\\"en\\">\\n  <tei:text><tei:fr |
| `test_font_glyph_fallback.TestGlyphFallback.test_single_face_has_no_fallback_feature` | pass |  |
| `test_font_glyph_fallback.TestGlyphFallback.test_tail_faces_are_guarded_ordered_and_lua_escaped` | pass |  |
| `test_font_normal_sizes.TestFontSizeResolution.test_deferred_resolution_pairs_each_face_with_its_size` | pass |  |
| `test_font_normal_sizes.TestFontSizeResolution.test_python_resolution_keeps_the_selected_entry_size` | pass |  |

error: 7, fail: 18, not portable: 9, pass: 71
