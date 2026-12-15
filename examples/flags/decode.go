package flags

import (
	"bytes"
	"encoding/json"
	"errors"
	"regexp"
	"strconv"
	"unicode/utf8"
)

var (
	validKey     = regexp.MustCompile(`^[a-z][a-z0-9._-]{0,63}$`)
	errStructure = errors.New("нарушена структура снимка")
)

func decode(raw []byte, environment string) (int64, map[string]bool, error) {
	// json.Valid проверяет весь вход, включая отсутствие второго значения.
	if !utf8.Valid(raw) || !json.Valid(raw) {
		return 0, nil, errors.New("некорректный JSON")
	}
	fields, err := object(raw)
	if err != nil || len(fields) != 3 {
		return 0, nil, errStructure
	}
	var name string
	if err := json.Unmarshal(fields["environment"], &name); err != nil || name == "" {
		return 0, nil, errStructure
	}
	if name != environment {
		return 0, nil, errors.New("чужая среда")
	}
	version, err := strconv.ParseInt(string(fields["version"]), 10, 64)
	if err != nil || version < 0 {
		return 0, nil, errStructure
	}
	entries, err := object(fields["flags"])
	if err != nil {
		return 0, nil, err
	}
	values := make(map[string]bool, len(entries))
	for key, value := range entries {
		if !validKey.MatchString(key) {
			return 0, nil, errStructure
		}
		// Unmarshal в bool оставляет нулевое значение для null без ошибки.
		switch string(value) {
		case "true":
			values[key] = true
		case "false":
			values[key] = false
		default:
			return 0, nil, errStructure
		}
	}
	return version, values, nil
}

// object разбирает уже проверенный JSON. В отличие от Unmarshal в map,
// чтение ключей по очереди позволяет отвергать повторы до перезаписи.
func object(raw []byte) (map[string]json.RawMessage, error) {
	d := json.NewDecoder(bytes.NewReader(raw))
	first, err := d.Token()
	if err != nil || first != json.Delim('{') {
		return nil, errStructure
	}
	out := make(map[string]json.RawMessage)
	for d.More() {
		token, err := d.Token()
		key, ok := token.(string)
		if err != nil || !ok {
			return nil, errStructure
		}
		if _, exists := out[key]; exists {
			return nil, errStructure
		}
		var value json.RawMessage
		if err := d.Decode(&value); err != nil {
			return nil, errStructure
		}
		out[key] = value
	}
	return out, nil
}
