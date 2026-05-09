# Shed and Stack Structure — FSD Sabarmati Depot

## Sheds Managed by This User
Shed Incharge manages Sheds 2, 16, 17 (non-railway siding godowns).

## Individual Shed Stack Card URLs

| Shed | URL | Stack ID |
|------|-----|----------|
| Shed 2  | https://annadarpan.in/stackCard/ViewShed/stack/2148/2  | 2148 |
| Shed 16 | https://annadarpan.in/stackCard/ViewShed/stack/2162/16 | 2162 |
| Shed 17 | https://annadarpan.in/stackCard/ViewShed/stack/2163/17 | 2163 |

URL Pattern: https://annadarpan.in/stackCard/ViewShed/stack/{stack_id}/{shed_number}

## Stack Numbering Convention

Format: #[ShedNumber][Compartment][StackNumber]

| Part | Meaning | Example |
|------|---------|---------|
| 17 | Shed number | Shed 17 |
| A  | Compartment letter | Compartment A |
| 01 | Stack number (2-digit zero-padded) | Stack 1 |

### Examples
- #17A01 = Shed 17, Compartment A, Stack 1
- #2B03  = Shed 2, Compartment B, Stack 3
- #16A02 = Shed 16, Compartment A, Stack 2

## Compartments Per Shed

- Shed 2:  Compartments A, B, C, D (four compartments)
- Shed 16: Compartments A, B (two compartments)
- Shed 17: Compartments A, B (two compartments)

## Stack Listing Per Shed

### Shed 2 Stacks
#2A01, #2A02, #2A03 ... (Compartment A)
#2B01, #2B02, #2B03 ... (Compartment B)
#2C01, #2C02, #2C03 ... (Compartment C)
#2D01, #2D02, #2D03 ... (Compartment D)

### Shed 16 Stacks
#16A01, #16A02 ... (Compartment A)
#16B01, #16B02 ... (Compartment B)

### Shed 17 Stacks
#17A01, #17A02 ... (Compartment A)
#17B01, #17B02 ... (Compartment B)

## Tool Names for Fetching Stack Cards
- shed_2_stack_card  → fetches Shed 2 stack card
- shed_16_stack_card → fetches Shed 16 stack card
- shed_17_stack_card → fetches Shed 17 stack card
- shed_overview      → fetches all sheds overview (combined view)
