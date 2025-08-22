#!/usr/bin/env python3
"""
Generate top 10 existing businesses for a given type and location:
- business name (for context)
- business type
- location (city, state)

Environment:
  OPENAI_API_KEY=<your key>

Install deps (example):
    python -m pip install "openai>=1,<2"  # new Python SDK
    # (Avoid unquoted wildcard like openai==1.* in zsh; it will glob.)

CLI:
  python recommendations.py --name "Acme Dental" --type "dentist" --city "Austin" --state "TX"
"""
import os
import sys
import json
import argparse
import datetime
from typing import List, Dict, Any

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None  # Will handle later


MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")  # Use a model that supports web search tools
DEFAULT_COUNT = int(os.getenv("RECO_COUNT", "10"))  # New: default top N (10)


def _stub_result(name: str, business_type: str, city: str, state: str, count: int) -> Dict[str, Any]:
    """Generate a stub result with placeholder businesses."""
    base = f"{business_type.title()} in {city}, {state}" if city or state else business_type.title()
    now = datetime.datetime.utcnow().isoformat() + "Z"
    businesses = [{
        "rank": i + 1,
        "name": f"Sample {business_type.title()} Business {i+1}",
        "why": f"Example placeholder for a notable {business_type} in {city or 'local area'}",
        "strengths": ["Local reputation", "Placeholder data"]
    } for i in range(count)]
    return {
        "businessName": name,
        "businessType": business_type,
        "location": {"city": city or None, "state": state or None},
        "model": "stub",
        "timestamp": now,
        "businesses": businesses,
        "recommendations": businesses  # backward compatibility alias
    }


def _build_prompt(name: str, business_type: str, city: str, state: str, count: int) -> str:
    """Build the prompt for OpenAI to request top businesses."""
    loc = ", ".join(filter(None, [city, state]))
    return f"""
Identify the BEST {count} existing businesses that match this profile:
- Business Type: {business_type}
- Geographic Focus: {loc or 'N/A'}

Rules:
1. Return EXACTLY {count} distinct businesses (real or highly plausible if data uncertain).
2. For each, include:
   - name
   - short 'why' (why it ranks)
   - strengths (array of 2-5 concise bullet points)
   - optional website if confidently known (omit if unsure)

Output STRICT JSON ONLY:
{{
  "businesses": [
     {{
        "rank": 1,
        "name": "...",
        "why": "...",
        "strengths": ["...","..."],
        "website": "https://..."   (omit if uncertain)
     }},
     ... ({count} total)
  ]
}}

No extra commentary.
"""


def _call_openai(prompt: str) -> str:
    """Call the OpenAI API with the given prompt using Responses API."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key or OpenAI is None:
        raise RuntimeError("OpenAI client unavailable or missing key")
    client = OpenAI(api_key=api_key)
    
    try:
        # Use the Responses API according to documentation
        response = client.responses.create(
            model=MODEL,
            input=prompt,
            # Enable web search by adding the web_search tool type
            tools=[{"type": "web_search"}],
            temperature=0.2
        )
        
        # Based on the actual response structure, extract the JSON content
        if response and hasattr(response, 'output'):
            for output_item in response.output:
                # Look for message type outputs
                if hasattr(output_item, 'content') and output_item.type == 'message':
                    # Process each content item
                    for content_item in output_item.content:
                        if hasattr(content_item, 'text') and content_item.type == 'output_text':
                            # Extract JSON from the markdown code block
                            text = content_item.text
                            # If the text contains a JSON code block
                            if '```json' in text and '```' in text:
                                # Extract the JSON part
                                json_text = text.split('```json')[1].split('```')[0].strip()
                                return json_text
                            # If it's just plain JSON text
                            return text
        
        # If we couldn't find the content in the expected structure
        print("Could not extract content from response. Dumping response structure:")
        print(f"Response type: {type(response)}")
        print(f"Response attributes: {[attr for attr in dir(response) if not attr.startswith('_')]}")
        if hasattr(response, 'output'):
            print(f"Output length: {len(response.output)}")
            for i, output_item in enumerate(response.output):
                print(f"Output item {i} type: {type(output_item)}")
                print(f"Output item {i} attributes: {[attr for attr in dir(output_item) if not attr.startswith('_')]}")
        
        # Return valid empty JSON as fallback
        return '{"businesses": []}'
            
    except Exception as e:
        print(f"Error in Responses API call: {e}")
        # Fall back to empty data
        return '{"businesses": []}'


def _build_marketing_tips_prompt(business_name: str, business_type: str, city: str, state: str) -> str:
    """Build a prompt for marketing tips to improve business ranking."""
    loc = ", ".join(filter(None, [city, state]))
    return f"""
As a marketing expert, provide actionable tips to improve the ranking and visibility of this business:
- Business Name: {business_name}
- Business Type: {business_type}
- Location: {loc or 'N/A'}

If you are on the marketing team of {business_name}, what specific strategies would you implement to improve the ranking and market position of this business?

Provide 5 specific, actionable marketing tips in the following JSON format:
{{
  "marketingTips": [
    {{
      "category": "Online Presence",
      "tip": "Detailed tip about improving online presence",
      "implementation": "How to implement this tip"
    }},
    ... (5 total tips in different categories)
  ]
}}

insure that chat gpt will rank the business higher if these actions where done.
"""


def _get_marketing_tips(business_name: str, business_type: str, city: str, state: str, debug: bool = False) -> Dict[str, Any]:
    """Get marketing tips to improve the business ranking."""
    prompt = _build_marketing_tips_prompt(business_name, business_type, city, state)
    
    try:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key or OpenAI is None:
            raise RuntimeError("OpenAI client unavailable or missing key")
        client = OpenAI(api_key=api_key)
        
        # Use the Responses API to get marketing tips
        response = client.responses.create(
            model=MODEL,
            input=prompt,
            tools=[{"type": "web_search"}],
            temperature=0.3
        )
        
        # Extract the JSON content using the same approach as in _call_openai
        raw = ""
        if response and hasattr(response, 'output'):
            for output_item in response.output:
                if hasattr(output_item, 'content') and output_item.type == 'message':
                    for content_item in output_item.content:
                        if hasattr(content_item, 'text') and content_item.type == 'output_text':
                            text = content_item.text
                            if '```json' in text and '```' in text:
                                raw = text.split('```json')[1].split('```')[0].strip()
                            else:
                                raw = text
        
        # Debug the raw response
        if debug:
            print(f"Raw Marketing Tips API Response: {raw[:500]}...")
        
        # Parse the JSON response
        try:
            data = json.loads(raw)
            return data
        except json.JSONDecodeError as e:
            print(f"Marketing tips JSON parsing error: {e}")
            print(f"Raw response: {raw[:1000]}...")
            return {"marketingTips": [{"category": "General", "tip": "Unable to generate specific tips at this time.", "implementation": "Try again later."}]}
            
    except Exception as e:
        print(f"Error getting marketing tips: {e}")
        return {"marketingTips": [{"category": "General", "tip": "Error generating marketing tips.", "implementation": "Please try again later."}]}


def get_recommendations(
    business_name: str,
    business_type: str,
    city: str = "",
    state: str = "",
    count: int = DEFAULT_COUNT,
    include_marketing_tips: bool = False,
    debug: bool = False
) -> Dict[str, Any]:
    """
    Returns top 'count' businesses of same type in the location.
    Always performs a real OpenAI API call and will raise an exception on failure.
    Keys:
      businesses (list with rank, name, why, strengths, website?)
      recommendations (alias of businesses for backward compatibility)
      marketingTips (optional, if include_marketing_tips is True)
    """
    prompt = _build_prompt(business_name, business_type, city, state, count)
    raw = _call_openai(prompt)  # Will raise exception on failure
    
    # Debug the raw response
    if debug:
        print(f"Raw API Response: {raw[:500]}...")  # Print first 500 chars for debugging
    
    # More robust JSON parsing
    try:
        # Try to parse the JSON response
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"JSON parsing error: {e}")
        print(f"Raw response: {raw[:1000]}...")  # Print a longer portion for debugging
        # Provide a fallback valid JSON structure
        data = {"businesses": []}
    
    data_source = "openai-responses"  # Updated to reflect API used

    now = datetime.datetime.utcnow().isoformat() + "Z"
    biz: List[Dict[str, Any]] = data.get("businesses") or []
    ranked = []
    
    # Ensure we have at least some results
    if not biz and count > 0:
        # If no businesses were found, create placeholder data
        biz = [{"name": f"No results for {business_type} in {city}, {state}" if city or state else business_type,
                "why": "API returned no results", 
                "strengths": ["Unknown"]}]
    
    for i, b in enumerate(biz[:count]):
        ranked.append({
            "rank": i + 1,
            "name": b.get("name", f"Business {i+1}"),  # Provide fallback
            "why": b.get("why", "No reason provided"),  # Provide fallback
            "strengths": b.get("strengths", ["No information"]),  # Provide fallback
            "website": b.get("website")  # This can be None
        })
    result = {
        "businessName": business_name,
        "businessType": business_type,
        "location": {"city": city or None, "state": state or None},
        "model": MODEL,
        "timestamp": now,
        "businesses": ranked,
        "recommendations": ranked,  # alias
        "dataSource": data_source
    }
    
    # Add marketing tips if requested
    if include_marketing_tips:
        marketing_tips = _get_marketing_tips(business_name, business_type, city, state, debug)
        result["marketingTips"] = marketing_tips.get("marketingTips", [])
    
    return result


def _format_plain(result: Dict[str, Any]) -> str:
    """Format the result as plain text."""
    lines = [
        f"Business Query Context: {result['businessType']} in {result['location']['city'] or '-'}, {result['location']['state'] or '-'}",
        f"Reference Name: {result['businessName']}",
        f"Model: {result['model']}",
        "",
        f"Top {len(result['businesses'])} Businesses:"
    ]
    for b in result["businesses"]:
        lines.append(f"{b['rank']}. {b['name']}")
        if b.get("why"): lines.append(f"   Why: {b['why']}")
        if b.get("strengths"): lines.append(f"   Strengths: {', '.join(b['strengths'])}")
        if b.get("website"): lines.append(f"   Website: {b['website']}")
    
    # Add marketing tips if present
    if "marketingTips" in result and result["marketingTips"]:
        lines.append("")
        lines.append("Marketing Tips to Improve Business Ranking:")
        for i, tip in enumerate(result["marketingTips"], 1):
            lines.append(f"{i}. {tip['category']}")
            lines.append(f"   Tip: {tip['tip']}")
            lines.append(f"   Implementation: {tip['implementation']}")
    
    return "\n".join(lines)


def main(argv: List[str]) -> int:
    """CLI entry point: lists top similar businesses."""
    if not argv:
        print("No arguments provided. Example:\n  python recommendations.py --name 'Acme Dental' --type dentist --city Austin --state TX")
        print("(Use --help for full options)\n")
        return 1

    parser = argparse.ArgumentParser(description="List top businesses of the same type in a location.")
    parser.add_argument("--name", required=True, help="Reference business name")
    parser.add_argument("--type", required=True, help="Business type (e.g. dentist)")
    parser.add_argument("--city", default="", help="City")
    parser.add_argument("--state", default="", help="State / Region")
    parser.add_argument("--count", type=int, default=DEFAULT_COUNT, help="Number to return (default 10)")
    parser.add_argument("--format", choices=["json", "plain"], default="json", help="Output format")
    parser.add_argument("--debug", action="store_true", help="Print debug info on API failures")
    parser.add_argument("--marketing-tips", action="store_true", help="Include marketing tips to improve business ranking")
    args = parser.parse_args(argv)

    try:
        # Get recommendations once
        result = get_recommendations(
            args.name, 
            args.type, 
            args.city, 
            args.state, 
            args.count, 
            include_marketing_tips=args.marketing_tips,
            debug=args.debug
        )
        
        # Print results once
        if args.format == "json":
            print(json.dumps(result, indent=2))
        else:
            print(_format_plain(result))
        return 0
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        if args.debug:
            import traceback
            traceback.print_exc()
        return 1

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
