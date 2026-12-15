// Package flags реализует учебную модель локального чтения флагов без сети.
package flags

import (
	"errors"
	"maps"
	"sync"
	"time"
)

// Result связывает значение и источник одного вызова Bool.
type Result struct {
	Value   bool
	Source  string
	Version int64
}

// Status сохраняет сведения даже об истёкшем снимке.
// Возраст и версия определены только при HasSnapshot.
type Status struct {
	HasSnapshot bool
	Age         time.Duration
	Version     int64
	LastError   string
}

// Client допускает одновременные вызовы методов. Клиент нельзя копировать.
type Client struct {
	environment string
	now         func() time.Time

	mu        sync.RWMutex
	values    map[string]bool // nil до первой загрузки, после публикации карта неизменна
	version   int64
	confirmed time.Time
	lastError string
}

// New создаёт пустой кеш для test или prod. Для работы передайте time.Now,
// для испытаний — потокобезопасные часы с неубывающими показаниями.
func New(environment string, now func() time.Time) (*Client, error) {
	if environment != "test" && environment != "prod" {
		return nil, errors.New("неизвестная среда")
	}
	if now == nil {
		return nil, errors.New("не заданы часы")
	}
	return &Client{environment: environment, now: now}, nil
}

// ApplyJSON принимает полный снимок либо подтверждает идентичный повтор.
// Ошибка обновляет только диагностику, сохраняя прежний срок действия.
func (c *Client) ApplyJSON(raw []byte) error {
	version, values, err := decode(raw, c.environment)

	c.mu.Lock()
	defer c.mu.Unlock()
	// За время декодирования другой вызов мог принять более новую версию.
	if err == nil && c.values != nil {
		switch {
		case version < c.version:
			err = errors.New("устаревшая версия")
		case version == c.version && !maps.Equal(c.values, values):
			err = errors.New("данные той же версии изменились")
		}
	}
	if err != nil {
		c.lastError = err.Error()
		return err
	}
	c.version, c.values, c.confirmed = version, values, c.now()
	c.lastError = ""
	return nil
}

// Bool возвращает резерв, если ключ отсутствует или возраст достиг 60 с.
func (c *Client) Bool(key string, fallback bool) Result {
	c.mu.RLock()
	defer c.mu.RUnlock()
	if value, ok := c.values[key]; ok && c.now().Sub(c.confirmed) < time.Minute {
		return Result{Value: value, Source: "snapshot", Version: c.version}
	}
	return Result{Value: fallback, Source: "default"}
}

// Status сообщает состояние на момент вызова независимо от последнего Bool.
func (c *Client) Status() Status {
	c.mu.RLock()
	defer c.mu.RUnlock()
	s := Status{HasSnapshot: c.values != nil, Version: c.version, LastError: c.lastError}
	if s.HasSnapshot {
		s.Age = c.now().Sub(c.confirmed)
	}
	return s
}
