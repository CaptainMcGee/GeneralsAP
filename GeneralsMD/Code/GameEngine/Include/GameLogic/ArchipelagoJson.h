#pragma once

#include <cctype>
#include <cstdlib>
#include <cmath>
#include <map>
#include <string>
#include <vector>

// Shared with slot-data loading; independent of engine globals for contract tests.
namespace ArchipelagoJson {
struct JsonValue
{
	enum Type
	{
		JSON_NULL,
		JSON_BOOL,
		JSON_NUMBER,
		JSON_STRING,
		JSON_ARRAY,
		JSON_OBJECT
	};

	Type type;
	bool boolValue;
	double numberValue;
	std::string stringValue;
	std::vector<JsonValue> arrayValue;
	std::map<std::string, JsonValue> objectValue;

	JsonValue() : type( JSON_NULL ), boolValue( false ), numberValue( 0.0 ) {}

	const JsonValue* get( const char* key ) const
	{
		if ( type != JSON_OBJECT )
			return NULL;
		std::map<std::string, JsonValue>::const_iterator it = objectValue.find( key );
		return it == objectValue.end() ? NULL : &it->second;
	}
};

class JsonParser
{
public:
	JsonParser( const std::string& text ) : m_text( text ), m_pos( 0 ), m_depth( 0 ) {}

	bool parse( JsonValue& out, std::string& error )
	{
		skipWhitespace();
		if ( !parseValue( out, error ) )
			return false;
		skipWhitespace();
		if ( m_pos != m_text.size() )
		{
			error = "unexpected trailing JSON content";
			return false;
		}
		return true;
	}

private:
	void skipWhitespace()
	{
		while ( m_pos < m_text.size() && isspace( (unsigned char)m_text[m_pos] ) )
			++m_pos;
	}

	bool parseValue( JsonValue& out, std::string& error )
	{
		if ( m_depth >= 64 ) { error = "JSON nesting limit exceeded"; return false; }
		struct DepthGuard { unsigned& depth; DepthGuard(unsigned& d) : depth(d) { ++depth; } ~DepthGuard() { --depth; } } guard(m_depth);
		skipWhitespace();
		if ( m_pos >= m_text.size() )
		{
			error = "unexpected end of JSON";
			return false;
		}

		const char ch = m_text[m_pos];
		if ( ch == '{' )
			return parseObject( out, error );
		if ( ch == '[' )
			return parseArray( out, error );
		if ( ch == '"' )
		{
			out.type = JsonValue::JSON_STRING;
			return parseString( out.stringValue, error );
		}
		if ( ch == '-' || isdigit( (unsigned char)ch ) )
			return parseNumber( out, error );
		if ( m_text.compare( m_pos, 4, "true" ) == 0 )
		{
			m_pos += 4;
			out.type = JsonValue::JSON_BOOL;
			out.boolValue = true;
			return true;
		}
		if ( m_text.compare( m_pos, 5, "false" ) == 0 )
		{
			m_pos += 5;
			out.type = JsonValue::JSON_BOOL;
			out.boolValue = false;
			return true;
		}
		if ( m_text.compare( m_pos, 4, "null" ) == 0 )
		{
			m_pos += 4;
			out.type = JsonValue::JSON_NULL;
			return true;
		}

		error = "unexpected JSON token";
		return false;
	}

	bool parseObject( JsonValue& out, std::string& error )
	{
		out = JsonValue();
		out.type = JsonValue::JSON_OBJECT;
		++m_pos;
		skipWhitespace();
		if ( m_pos < m_text.size() && m_text[m_pos] == '}' )
		{
			++m_pos;
			return true;
		}

		while ( m_pos < m_text.size() )
		{
			std::string key;
			if ( m_text[m_pos] != '"' || !parseString( key, error ) )
				return false;
			skipWhitespace();
			if ( m_pos >= m_text.size() || m_text[m_pos] != ':' )
			{
				error = "expected ':' in JSON object";
				return false;
			}
			++m_pos;
			JsonValue value;
			if ( !parseValue( value, error ) )
				return false;
			if ( !out.objectValue.insert(std::make_pair(key, value)).second )
			{ error = "duplicate JSON object key"; return false; }
			skipWhitespace();
			if ( m_pos < m_text.size() && m_text[m_pos] == '}' )
			{
				++m_pos;
				return true;
			}
			if ( m_pos >= m_text.size() || m_text[m_pos] != ',' )
			{
				error = "expected ',' or '}' in JSON object";
				return false;
			}
			++m_pos;
			skipWhitespace();
		}

		error = "unterminated JSON object";
		return false;
	}

	bool parseArray( JsonValue& out, std::string& error )
	{
		out = JsonValue();
		out.type = JsonValue::JSON_ARRAY;
		++m_pos;
		skipWhitespace();
		if ( m_pos < m_text.size() && m_text[m_pos] == ']' )
		{
			++m_pos;
			return true;
		}

		while ( m_pos < m_text.size() )
		{
			JsonValue value;
			if ( !parseValue( value, error ) )
				return false;
			out.arrayValue.push_back( value );
			skipWhitespace();
			if ( m_pos < m_text.size() && m_text[m_pos] == ']' )
			{
				++m_pos;
				return true;
			}
			if ( m_pos >= m_text.size() || m_text[m_pos] != ',' )
			{
				error = "expected ',' or ']' in JSON array";
				return false;
			}
			++m_pos;
			skipWhitespace();
		}

		error = "unterminated JSON array";
		return false;
	}

	bool parseString( std::string& out, std::string& error )
	{
		if ( m_pos >= m_text.size() || m_text[m_pos] != '"' )
		{
			error = "expected JSON string";
			return false;
		}
		++m_pos;
		out.clear();
		while ( m_pos < m_text.size() )
		{
			char ch = m_text[m_pos++];
			if ( ch == '"' )
				return true;
			if ( ch != '\\' )
			{
				if ( (unsigned char)ch < 0x20 ) { error = "unescaped control character"; return false; }
				out.push_back( ch );
				continue;
			}
			if ( m_pos >= m_text.size() )
			{
				error = "unterminated JSON escape";
				return false;
			}
			const char esc = m_text[m_pos++];
			switch ( esc )
			{
				case '"': out.push_back( '"' ); break;
				case '\\': out.push_back( '\\' ); break;
				case '/': out.push_back( '/' ); break;
				case 'b': out.push_back( '\b' ); break;
				case 'f': out.push_back( '\f' ); break;
				case 'n': out.push_back( '\n' ); break;
				case 'r': out.push_back( '\r' ); break;
				case 't': out.push_back( '\t' ); break;
				case 'u':
				{
					unsigned code;
					if ( !parseHexCode(code, error) ) return false;
					if ( code >= 0xD800 && code <= 0xDBFF )
					{
						if ( m_text.compare(m_pos, 2, "\\u") != 0 ) { error = "missing low surrogate"; return false; }
						m_pos += 2;
						unsigned low;
						if ( !parseHexCode(low, error) || low < 0xDC00 || low > 0xDFFF ) { error = "invalid low surrogate"; return false; }
						code = 0x10000 + ((code - 0xD800) << 10) + low - 0xDC00;
					}
					else if ( code >= 0xDC00 && code <= 0xDFFF ) { error = "unpaired low surrogate"; return false; }
					if ( code <= 0x7F ) out.push_back((char)code);
					else
					{
						if ( code > 0xFFFF ) out.push_back((char)(0xF0 | (code >> 18)));
						if ( code > 0x7FF ) out.push_back((char)((code > 0xFFFF ? 0x80 : 0xE0) | ((code >> 12) & 0x3F)));
						out.push_back((char)((code > 0x7FF ? 0x80 : 0xC0) | ((code >> 6) & 0x3F)));
						out.push_back((char)(0x80 | (code & 0x3F)));
					}
					break;
				}
				default:
					error = "bad JSON escape";
					return false;
			}
		}
		error = "unterminated JSON string";
		return false;
	}

	bool parseHexCode(unsigned& code, std::string& error)
	{
		code = 0;
		for (int i = 0; i < 4; ++i)
		{
			if (m_pos >= m_text.size()) { error = "truncated unicode escape"; return false; }
			const char c = m_text[m_pos++];
			int digit = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
			if (digit < 0) { error = "invalid unicode escape"; return false; }
			code = (code << 4) | digit;
		}
		return true;
	}

	bool parseNumber( JsonValue& out, std::string& error )
	{
		const size_t start = m_pos;
		if ( m_text[m_pos] == '-' )
			++m_pos;
		if ( m_pos >= m_text.size() || !isdigit((unsigned char)m_text[m_pos]) ) { error = "missing number digits"; return false; }
		if ( m_text[m_pos] == '0' && m_pos + 1 < m_text.size() && isdigit((unsigned char)m_text[m_pos + 1]) ) { error = "leading zero"; return false; }
		while ( m_pos < m_text.size() && isdigit( (unsigned char)m_text[m_pos] ) )
			++m_pos;
		if ( m_pos < m_text.size() && m_text[m_pos] == '.' )
		{
			++m_pos;
			if ( m_pos >= m_text.size() || !isdigit((unsigned char)m_text[m_pos]) ) { error = "missing fractional digits"; return false; }
			while ( m_pos < m_text.size() && isdigit( (unsigned char)m_text[m_pos] ) )
				++m_pos;
		}
		if ( m_pos < m_text.size() && ( m_text[m_pos] == 'e' || m_text[m_pos] == 'E' ) )
		{
			++m_pos;
			if ( m_pos < m_text.size() && ( m_text[m_pos] == '-' || m_text[m_pos] == '+' ) )
				++m_pos;
			if ( m_pos >= m_text.size() || !isdigit((unsigned char)m_text[m_pos]) ) { error = "missing exponent digits"; return false; }
			while ( m_pos < m_text.size() && isdigit( (unsigned char)m_text[m_pos] ) )
				++m_pos;
		}
		if ( start == m_pos )
		{
			error = "bad JSON number";
			return false;
		}
		out.type = JsonValue::JSON_NUMBER;
		out.numberValue = atof( m_text.substr( start, m_pos - start ).c_str() );
		if ( !std::isfinite(out.numberValue) ) { error = "nonfinite number"; return false; }
		return true;
	}

	const std::string& m_text;
	size_t m_pos;
	unsigned m_depth;
};

}
