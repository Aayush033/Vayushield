"""VayuShield AI City & Air Quality Provider Registry."""

from typing import Any

# Configurable Indian Cities Registry with GPS Coordinates & Regional Context
INDIAN_CITIES: dict[str, dict[str, Any]] = {
    "delhi": {
        "display_name": "Delhi (NCR)",
        "state": "Delhi",
        "latitude": 28.6139,
        "longitude": 77.2090,
        "region": "Indo-Gangetic Plain",
        "winter_smog_risk": "Severe",
        "stations": [
            "Anand Vihar, Delhi - DPCC",
            "ITO, Delhi - CPCB",
            "RK Puram, Delhi - DPCC",
            "Punjabi Bagh, Delhi - DPCC",
            "Mandir Marg, Delhi - DPCC",
            "Lodhi Road, Delhi - IMD",
        ],
    },
    "gurugram": {
        "display_name": "Gurugram (NCR)",
        "state": "Haryana",
        "latitude": 28.4595,
        "longitude": 77.0266,
        "region": "Indo-Gangetic Plain",
        "winter_smog_risk": "Severe",
        "stations": ["Vikas Sadan, Gurugram - HSPCB", "Sector 51, Gurugram - HSPCB"],
    },
    "noida": {
        "display_name": "Noida (NCR)",
        "state": "Uttar Pradesh",
        "latitude": 28.5355,
        "longitude": 77.3910,
        "region": "Indo-Gangetic Plain",
        "winter_smog_risk": "Severe",
        "stations": ["Sector 62, Noida - UPPCB", "Sector 1, Noida - UPPCB"],
    },
    "ghaziabad": {
        "display_name": "Ghaziabad (NCR)",
        "state": "Uttar Pradesh",
        "latitude": 28.6692,
        "longitude": 77.4538,
        "region": "Indo-Gangetic Plain",
        "winter_smog_risk": "Severe",
        "stations": ["Vasundhara, Ghaziabad - UPPCB", "Sanjay Nagar, Ghaziabad - UPPCB"],
    },
    "ludhiana": {
        "display_name": "Ludhiana",
        "state": "Punjab",
        "latitude": 30.9010,
        "longitude": 75.8573,
        "region": "Indo-Gangetic Plain / Punjab Plains",
        "winter_smog_risk": "Very High",
        "stations": ["PAU, Ludhiana - PPCB"],
    },
    "amritsar": {
        "display_name": "Amritsar",
        "state": "Punjab",
        "latitude": 31.6340,
        "longitude": 74.8723,
        "region": "Indo-Gangetic Plain / Punjab Plains",
        "winter_smog_risk": "Very High",
        "stations": ["Golden Temple, Amritsar - PPCB"],
    },
    "chandigarh": {
        "display_name": "Chandigarh",
        "state": "Chandigarh UT",
        "latitude": 30.7333,
        "longitude": 76.7794,
        "region": "Sub-Himalayan Foothills",
        "winter_smog_risk": "Moderate to Poor",
        "stations": ["Sector 22, Chandigarh - CPCC", "Sector 53, Chandigarh - CPCC"],
    },
    "kanpur": {
        "display_name": "Kanpur",
        "state": "Uttar Pradesh",
        "latitude": 26.4499,
        "longitude": 80.3319,
        "region": "Indo-Gangetic Plain",
        "winter_smog_risk": "Severe",
        "stations": ["Nehru Nagar, Kanpur - UPPCB", "IIT Kanpur - UPPCB"],
    },
    "lucknow": {
        "display_name": "Lucknow",
        "state": "Uttar Pradesh",
        "latitude": 26.8467,
        "longitude": 80.9462,
        "region": "Indo-Gangetic Plain",
        "winter_smog_risk": "Very High",
        "stations": ["Talkatora, Lucknow - UPPCB", "Lalbagh, Lucknow - UPPCB"],
    },
    "patna": {
        "display_name": "Patna",
        "state": "Bihar",
        "latitude": 25.5941,
        "longitude": 85.1376,
        "region": "Indo-Gangetic Plain",
        "winter_smog_risk": "Severe",
        "stations": ["Muradpur, Patna - BSPCB", "DRM Office Danapur - BSPCB"],
    },
    "mumbai": {
        "display_name": "Mumbai",
        "state": "Maharashtra",
        "latitude": 19.0760,
        "longitude": 72.8777,
        "region": "Konkan Coastal",
        "winter_smog_risk": "Moderate to Poor",
        "stations": ["Bandra Kurla Complex, Mumbai - MPCB", "Colaba, Mumbai - MPCB"],
    },
    "pune": {
        "display_name": "Pune",
        "state": "Maharashtra",
        "latitude": 18.5204,
        "longitude": 73.8567,
        "region": "Deccan Plateau",
        "winter_smog_risk": "Moderate",
        "stations": ["Shivajinagar, Pune - MPCB", "Karve Road, Pune - MPCB"],
    },
    "bengaluru": {
        "display_name": "Bengaluru",
        "state": "Karnataka",
        "latitude": 12.9716,
        "longitude": 77.5946,
        "region": "South Deccan Plateau",
        "winter_smog_risk": "Moderate",
        "stations": ["BTM Layout, Bengaluru - KSPCB", "City Railway Station, Bengaluru - KSPCB"],
    },
    "hyderabad": {
        "display_name": "Hyderabad",
        "state": "Telangana",
        "latitude": 17.3850,
        "longitude": 78.4867,
        "region": "Deccan Plateau",
        "winter_smog_risk": "Moderate",
        "stations": ["Sanathnagar, Hyderabad - TSPCB", "Zoo Park, Hyderabad - TSPCB"],
    },
    "kolkata": {
        "display_name": "Kolkata",
        "state": "West Bengal",
        "latitude": 22.5726,
        "longitude": 88.3639,
        "region": "Lower Gangetic Plain",
        "winter_smog_risk": "Very High",
        "stations": ["Victoria Memorial, Kolkata - WBPCB", "Rabindra Bharati University - WBPCB"],
    },
    "chennai": {
        "display_name": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 13.0827,
        "longitude": 80.2707,
        "region": "Coromandel Coast",
        "winter_smog_risk": "Satisfactory to Moderate",
        "stations": ["Alandur, Chennai - TNPCB", "Manali, Chennai - TNPCB"],
    },
    "jaipur": {
        "display_name": "Jaipur",
        "state": "Rajasthan",
        "latitude": 26.9124,
        "longitude": 75.7873,
        "region": "Semi-Arid / Aravalli",
        "winter_smog_risk": "Poor to Very Poor",
        "stations": ["Adarsh Nagar, Jaipur - RSPCB", "Police Commissionerate, Jaipur - RSPCB"],
    },
}


def lookup_city_info(query: str) -> tuple[str, dict[str, Any]] | None:
    """Find city information by exact or partial name."""
    clean_q = query.lower().strip()
    if clean_q in INDIAN_CITIES:
        return clean_q, INDIAN_CITIES[clean_q]

    for key, info in INDIAN_CITIES.items():
        if clean_q in key or clean_q in info["display_name"].lower():
            return key, info

    return None
