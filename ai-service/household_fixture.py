"""Synthetic household records shared by unit and local model checks."""
sources = [
    dict(type="document",id=key,label=label,text=body)
    for key,label,body in [
        ("a","Orchid washer","Warranty reference WW-101. Invoice INR 18000."),
        ("b","Willow washer","Warranty reference WW-102. Invoice INR 20000."),
        ("c","Willow dryer","Warranty reference DR-103. Invoice INR 15000."),
        ("d","Orchid electricity","Balance INR 950. Due 12 Dec."),
        ("e","Willow electricity","Balance INR 800. Due 18 Dec."),
        ("f","Orchid बीमा","पॉलिसी संख्या बीमा HI-25"),
        ("g","Willow காப்பீடு","காப்பீடு எண் TA-82"),
    ]
]
cases = [
    ("washer warranty", "ab"), ("Willow warranty","bc"),
    ("What is my Orchid washer warranty reference?", "a"),
    ("dryer WW-101",""), ("Willow refrigerator warranty",""),
    ("WW-102","b"), ("Orchid dryer",""), ("electricity balance","de"),
    ("Orchid electricity due","d"), ("Willow balance","e"),
    ("Willow बीमा",""), ("Orchid पॉलिसी संख्या","f"),
    ("Willow காப்பீடு எண்","g"), ("Orchid காப்பீடு",""),
    ("कौन",""), ("Willow dryer invoice","c")
]
