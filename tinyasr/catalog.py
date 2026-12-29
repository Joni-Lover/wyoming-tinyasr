"""Speech models of TinyASR that the app can download, all from one commit of dkaraush/tinyasr.

A model is named after its languages. The value is the checksum git keeps for `models/<name>.tzf.gz`
at that commit. When the commit changes here, change it in the Dockerfile too.
"""

COMMIT = "c2e03f26442ab2e4b9e14c3919a85eede2f86d84"
BUILT_IN = "en-ru-uk"  # in the image, works without the internet
MODELS = {
    "am": "16a7dd25be899759c681947841406842d7687f32",
    "ar": "e5b5af55e1ffcb6a8810ac80c3f84070c519e02d",
    "be": "4511fad2161cfce94c09f848f9a7ce9930f0c2af",
    "bg-sr-hr-bs-sl-mk": "b9ac452fb4267758da0232cb4420d6fa2fa7e804",
    "bn": "ee34ebaeaf5d2688142e9a1fb9daab21744f19a0",
    "el": "5818dac493899ecc51719473660717419e3ff072",
    "en-es-it-pt": "fa7fd4dd5521159511303a93b307cef17dfbd7b7",
    "en-fa": "7e05ada18689b74815f301c02157c898bbd855a5",
    "en-km": "d27d2c9df9ecf6fdb60a7a4f5a08e22a402c2264",
    "en-ru-uk": "b3c9fc7d8f0270eaeae847dfb85d43e81450308f",
    "fa": "548616f1c77cf1bc24e23b851b1d4f83310f2871",
    "fr-de": "12ade73014b8d33d2b7b12fa23b8e8fd5e9180e0",
    "gu-bn-pa-si-or-as": "55dd275c1bdfaf5ed1d01f5681bac8d145a0c1f2",
    "he": "31950e1a4d12af7f8964f91aefaf7d0b8449eb45",
    "hi-mr-ur": "27176a4e7ca0cb5f1b4fe709a5c60c257c372aeb",
    "hu-fi-et": "06470ed242f8447ce4fbd9ff5474ab6a1bc18161",
    "id-ms": "e62b09365ba24bfeb475a8704dd6c37104669bf6",
    "ja": "72c82e4d2acc91d8a00adabec8f50d2e7c1266e4",
    "ka-hy": "912d07579523bce90740b97f6c34507873ecd3dd",
    "kk-ky": "2c7ee4f5d434a94861f4b47bc2fa406a59605ee1",
    "ko": "f9bdfb76ffc02fc10a2ae16b1b759f62f5679b08",
    "ku": "de6b8d4792a4e1aaaba0ccf8cc228ff0fa72f65a",
    "lt-lv": "86b59bf69fd4cba0d93dbf651f8c6f20320f57d8",
    "mn": "a41a44c3da359041fa0ba9e0a9220cd4bd11a799",
    "my": "43675ed1906ef782fd3e6638925d9512b7a50d9a",
    "nl-sv-no-da-is-af": "3899856af968762647f00c6d296a93497e87b93b",
    "pl-cs-sk": "793fdfaa21522e330f0e2d62b8bd8154be4d40df",
    "ro-sq": "46092b338d97dc2892daa5025f33ea5ce5cccf6c",
    "ta-te-kn-ml": "023013fca051f4992c716fc187a42eb3ffd15deb",
    "tg": "4890e8659d226ac50c34392eb592f522c1387aa7",
    "th-lo": "63c26a1290c918b402e7cb198f3a9e934bc73ff5",
    "tk": "4747052681da3087fc354083ac8924fad98e2e24",
    "tr-az": "1aaa2c366bd33dc6d269f126d5704a2b4aecc2c7",
    "tt-ba": "a1416247f9cfb009222f5ae4fe6ee2463b132fdb",
    "uz": "c401f86636f691edb358866ac1deafed68cc812f",
    "vi": "eeb9ddeb0ea627bf6e808eb1381d3c5a2d6fd790",
    "yue": "072482a3ba57013df0d1028769ff7af8dfa1e42d",
    "zh": "ba43ae0609a817720c61a403bf7f7dd3039740b4",
}
