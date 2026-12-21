# Points & Stays MCP

Official read-only remote **Model Context Protocol (`streamable-http`, v1.1.0)** server backed by daily-verified, keyless **CC BY 4.0** travel fine-print datasets on [Points & Stays](https://pointsandstays.com).

## Tools (6 Read-Only)

- `get_live_transfer_bonuses`: Active Dec 2026 credit card points transfer bonuses (Chase, Amex, Capital One), Dec 31 expiring travel credits countdown, and Q1 Wave sweet spots.
- `get_destination_fees_and_alerts`: Verified Dec 2026 - Q1 2027 Mexico & Caribbean mandatory tourist taxes, winter sargassum outlook, and airport transfer rules.
- `calculate_all_inclusive_true_cost`: Computes out-of-pocket all-inclusive stay cost including mandatory tourist taxes, club upgrades, private transfers, and tips.
- `get_airline_bag_and_delay_rules`: Verified 2026 US airline checked-bag fees, Basic Economy carry-on rules, US DOT automatic cash refund triggers, and EU261 compensation rules.
- `get_hotel_resort_fee_waivers`: Verified 2026 award resort-fee waivers (World of Hyatt, Hilton Honors, Marriott Bonvoy, IHG), 5th-night-free rules, and club-upgrade break-even thresholds.
- `get_q1_2027_resort_rates`: Live Winter & Q1 2027 Mexico and Caribbean all-inclusive resort rate ranges, cheapest booking windows, and excluded tourist taxes.

## Source and Connect

- Website & Open Data (CC BY 4.0): https://pointsandstays.com/data/
- Remote MCP Endpoint (Zero Auth): `https://pointsandstays-mcp.team-f86.workers.dev/mcp`
- Source Repository (MIT): https://github.com/DPWonder/pointsandstays-mcp
