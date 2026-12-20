#pragma once

#include "GameLogic/ArchipelagoJson.h"
#include <cstdio>
#include <fcntl.h>
#include <fstream>
#ifdef _WIN32
#include <io.h>
#include <share.h>
#else
#include <unistd.h>
#endif
#include <string>
#include <sstream>
#include <sys/stat.h>

// Opt-in, exclusive, bounded observation. Closing the stream does not certify
// process settlement or gameplay.
class TankPathfinderObservation
{
public:
	TankPathfinderObservation() : m_file(NULL), m_attempted(false), m_failed(false), m_sealed(false), m_sequence(0) {}
	TankPathfinderObservation(const TankPathfinderObservation&) = delete;
	TankPathfinderObservation& operator=(const TankPathfinderObservation&) = delete;
	~TankPathfinderObservation() { if (m_file) std::fclose(m_file); }
	bool active() const { return m_file && !m_failed; }
	bool sealed() const { return m_sealed; }
	unsigned sequence() const { return m_sequence; }
	const std::string& runId() const { return m_runId; }

	void begin(const std::string& directory, const char* fileStem = "TankPathfinderObservation",
		const char* caseName = "tank-pathfinder-evidence-v1", const std::string& slotHash = "")
	{
		if (m_attempted) return;
		m_attempted = true;
		const std::string base = directory + fileStem;
		std::ifstream in((base + ".json").c_str(), std::ios::binary);
		std::string raw(2049, '\0');
		in.read(&raw[0], 2049);
		raw.resize(static_cast<size_t>(in.gcount()));
		if (raw.empty() || raw.size() > 2048) return;
		ArchipelagoJson::JsonValue doc;
		std::string error;
		if (!ArchipelagoJson::JsonParser(raw).parse(doc, error) || doc.type != ArchipelagoJson::JsonValue::JSON_OBJECT
			|| doc.objectValue.size() != (slotHash.empty() ? 4 : 5)) return;
		const auto* version = doc.get("schemaVersion");
		const auto* enabled = doc.get("enabled");
		const auto* id = doc.get("caseId");
		const auto* run = doc.get("runId");
		if (!version || version->type != ArchipelagoJson::JsonValue::JSON_NUMBER || version->numberValue != 1
			|| !enabled || enabled->type != ArchipelagoJson::JsonValue::JSON_BOOL || !enabled->boolValue
			|| !id || id->type != ArchipelagoJson::JsonValue::JSON_STRING || id->stringValue != caseName
			|| !run || run->type != ArchipelagoJson::JsonValue::JSON_STRING || run->stringValue.size() != 32) return;
		if (!slotHash.empty())
		{
			const auto* hash = doc.get("slotDataHash");
			if (!hash || hash->type != ArchipelagoJson::JsonValue::JSON_STRING || hash->stringValue != slotHash) return;
		}
		for (char c : run->stringValue)
			if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return;
		int fd = -1;
		const std::string path = base + ".ndjson";
#ifdef _WIN32
		if (_sopen_s(&fd, path.c_str(), _O_CREAT | _O_EXCL | _O_WRONLY | _O_BINARY,
			slotHash.empty() ? _SH_DENYRW : _SH_DENYWR, _S_IREAD | _S_IWRITE) != 0) return;
		m_file = _fdopen(fd, "wb");
		if (!m_file) { _close(fd); return; }
#else
		fd = open(path.c_str(), O_CREAT | O_EXCL | O_WRONLY, S_IRUSR | S_IWUSR);
		if (fd < 0) return;
		m_file = fdopen(fd, "wb");
		if (!m_file) { close(fd); return; }
#endif
		m_runId = run->stringValue;
		m_lineBytes = slotHash.empty() ? 2048 : 8192;
	}

	void write(const std::string& line)
	{
		if (!active()) return;
		if (m_sequence >= 512 || line.empty() || line.size() + 1 > m_lineBytes
			|| line.find('\n') != std::string::npos || line.find('\r') != std::string::npos
			|| std::fwrite(line.data(), 1, line.size(), m_file) != line.size()
			|| std::fputc('\n', m_file) == EOF || std::fflush(m_file) != 0)
		{
			m_failed = true;
			return;
		}
		++m_sequence;
	}
	void fail() { m_failed = true; }
	void seal() { m_sealed = true; }
	void boundary(const char* event)
	{
		if (!active()) return;
		std::ostringstream out;
		out << "{\"schemaVersion\":1,\"kind\":\"tank_pathfinder_lifecycle\",\"caseId\":\"tank-pathfinder-evidence-v1\",\"runId\":\""
			<< m_runId << "\",\"sequence\":" << m_sequence << ",\"event\":\"" << event << "\"}";
		write(out.str());
	}
	void close()
	{
		if (m_file)
		{
			if (std::fclose(m_file) != 0) m_failed = true;
			m_file = NULL;
		}
	}
private:
	std::FILE* m_file;
	bool m_attempted, m_failed, m_sealed;
	unsigned m_sequence;
	unsigned m_lineBytes = 2048;
	std::string m_runId;
};
